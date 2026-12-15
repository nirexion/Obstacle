"""
OBSTACLE Generation 3 Powerhouse Test Suite:
  1. Static Ownership, Move, Borrow, and Lifetime Checker (E501-E506)
  2. Structured Concurrency (`async action`, `spawn`, `await`, thread-safe `Channel`)
  3. Native AOT Machine-Code Compiler (`--native -O3`) & SSA LLVM IR Emitter (`--emit-llvm`)
  4. Package Manager (`obstacle.toml` + deterministic SHA-256 `obstacle.lock` + ModuleResolver)
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cli.obs import compile_and_run_source, main as cli_main
from compiler.codegen.native_aot import compile_program_to_native, emit_llvm_ir
from compiler.diagnostics.errors import SemanticError
from compiler.lexer.lexer import Lexer
from compiler.parser.parser import Parser
from compiler.pkg.manager import PackageManager
from compiler.semantic.analyzer import SemanticAnalyzer


class TestStaticBorrowChecker(unittest.TestCase):
    """Verifies real compile-time static ownership and borrow safety rules E501-E506."""

    def _analyze(self, source: str):
        tokens = Lexer(source, filename="borrow_test.obs").tokenize()
        prog = Parser(tokens, source=source, filename="borrow_test.obs").parse()
        return SemanticAnalyzer(source=source, filename="borrow_test.obs").analyze(prog)

    def test_valid_borrow_share_and_release(self):
        src = """
module ok_mem
store buf = "Tensor_Weights_01"
store v1 = borrow buf
store v2 = borrow buf
show(v1 + " | " + v2)
store s1 = share buf
store s2 = share buf
show(s1 + " / " + s2)
store tmp = "Scratch"
release tmp
"""
        res = compile_and_run_source(src, filename="ok_mem.obs")
        self.assertTrue(res["success"], res["diagnostics"])
        self.assertEqual(
            res["execution"]["stdout"],
            ["Tensor_Weights_01 | Tensor_Weights_01", "Tensor_Weights_01 / Tensor_Weights_01"],
        )

    def test_e501_use_after_move(self):
        src = """
store a = own "UniqueHandle"
store b = own a
show(a)
"""
        with self.assertRaises(SemanticError) as ctx:
            self._analyze(src)
        self.assertEqual(ctx.exception.code, "E501")
        self.assertIn("moved", ctx.exception.message.lower())

    def test_e501_implicit_move_of_owned_binding(self):
        src = """
store a = own "OwnedPayload"
store b = a
show(a)
"""
        with self.assertRaises(SemanticError) as ctx:
            self._analyze(src)
        self.assertEqual(ctx.exception.code, "E501")

    def test_e502_use_after_release(self):
        src = """
store handle = "FileHandle"
release handle
show(handle)
"""
        with self.assertRaises(SemanticError) as ctx:
            self._analyze(src)
        self.assertEqual(ctx.exception.code, "E502")
        self.assertIn("released", ctx.exception.message.lower())

    def test_e503_double_release(self):
        src = """
store handle = "FileHandle"
release handle
release handle
"""
        with self.assertRaises(SemanticError) as ctx:
            self._analyze(src)
        self.assertEqual(ctx.exception.code, "E503")
        self.assertIn("double release", ctx.exception.message.lower())

    def test_e504_conflicting_mutable_and_immutable_borrows(self):
        src = """
change buf = "Buffer"
store r1 = borrow buf
store r2 = borrow mut buf
show(r1)
"""
        with self.assertRaises(SemanticError) as ctx:
            self._analyze(src)
        self.assertEqual(ctx.exception.code, "E504")

    def test_e504_cannot_mutably_borrow_immutable_binding(self):
        src = """
store buf = "Immutable"
store m = borrow mut buf
show(m)
"""
        with self.assertRaises(SemanticError) as ctx:
            self._analyze(src)
        self.assertEqual(ctx.exception.code, "E504")

    def test_e505_cannot_mutate_while_borrowed(self):
        src = """
change counter = 10
store ref = borrow counter
counter = 20
show(ref)
"""
        with self.assertRaises(SemanticError) as ctx:
            self._analyze(src)
        self.assertEqual(ctx.exception.code, "E505")

    def test_scoped_borrow_ends_allowing_mutation(self):
        src = """
change counter = 10
when true:
    store ref = borrow counter
    show(ref)
counter = 25
show(counter)
"""
        res = compile_and_run_source(src, filename="scoped_borrow.obs")
        self.assertTrue(res["success"], res["diagnostics"])
        self.assertEqual(res["execution"]["stdout"], ["10", "25"])

    def test_e506_dangling_borrow_escape(self):
        src = """
action bad_ref() -> Text:
    store local_buf = "Ephemeral"
    return borrow local_buf
"""
        with self.assertRaises(SemanticError) as ctx:
            self._analyze(src)
        self.assertEqual(ctx.exception.code, "E506")
        self.assertIn("dangle", ctx.exception.message.lower())


class TestStructuredConcurrencyAndChannels(unittest.TestCase):
    """Verifies real multithreaded async/spawn/await and Channel execution on OBIR VM."""

    def test_spawn_await_and_channel_pipeline_vm(self):
        src = """
module conc_demo

async action compute_square(n: Int) -> Int:
    return n * n

async action producer(ch: Channel, start: Int) -> Int:
    channel_send(ch, start * 10)
    channel_send(ch, (start + 1) * 10)
    return 2

store ch = channel_new()
store t1 = spawn compute_square(12)
store t2 = spawn compute_square(15)
store p1 = spawn producer(ch, 3)

store r1 = await t1
store r2 = await t2
store sent = await p1

store m1 = channel_recv(ch)
store m2 = channel_recv(ch)

show("Squares: " + str(r1) + ", " + str(r2))
show("Channel sum: " + str(m1 + m2) + " (sent=" + str(sent) + ")")
"""
        res = compile_and_run_source(src, filename="conc_demo.obs")
        self.assertTrue(res["success"], res["diagnostics"])
        self.assertEqual(
            res["execution"]["stdout"],
            ["Squares: 144, 225", "Channel sum: 70 (sent=2)"],
        )


@unittest.skipUnless(shutil.which("g++") or shutil.which("clang++"), "C++20 compiler required for Native AOT tests")
class TestNativeAOTAndLLVMIR(unittest.TestCase):
    """Verifies standalone ELF native binaries, VM parity, LLVM IR emission, and real speed."""

    def test_native_aot_full_feature_parity_with_vm(self):
        src = """
module parity_test

data Point:
    x: Int
    y: Int

action fib(n: Int) -> Int:
    when n <= 1:
        return n
    return fib(n - 1) + fib(n - 2)

async action double_val(v: Int) -> Int:
    return v * 2

store p = Point(x = 3, y = 4)
show("Point: " + str(p.x) + "," + str(p.y))
show("Fib(12): " + str(fib(12)))

change total: Int = 0
for i in 1..=10:
    total += i
show("Sum: " + str(total))

attempt:
    raise "expected failure"
rescue err:
    show("Rescued: " + err.message)

store ch = channel_new()
channel_send(ch, 42)
store task = spawn double_val(21)
show("Async: " + str(await task) + " Chan: " + str(channel_recv(ch)))
"""
        vm_res = compile_and_run_source(src, filename="parity.obs")
        self.assertTrue(vm_res["success"], vm_res["diagnostics"])

        tokens = Lexer(src, filename="parity.obs").tokenize()
        prog = Parser(tokens, source=src, filename="parity.obs").parse()
        SemanticAnalyzer(source=src, filename="parity.obs").analyze(prog)

        with tempfile.TemporaryDirectory() as tmp:
            bin_path = os.path.join(tmp, "parity_bin")
            build_res = compile_program_to_native(prog, output_path=bin_path, opt_level="O3")
            self.assertTrue(os.path.isfile(build_res.binary_path))
            self.assertGreater(build_res.binary_size_bytes, 1000)

            proc = subprocess.run([build_res.binary_path], capture_output=True, text=True, check=True)
            self.assertEqual(proc.stdout.strip().splitlines(), vm_res["execution"]["stdout"])

    def test_emit_llvm_ir_valid_ssa_structure(self):
        src = """
module math_ir

action add_mul(a: Int, b: Int) -> Int:
    store s = a + b
    return s * 2

show(add_mul(4, 5))
"""
        tokens = Lexer(src, filename="math_ir.obs").tokenize()
        prog = Parser(tokens, source=src, filename="math_ir.obs").parse()
        SemanticAnalyzer(source=src, filename="math_ir.obs").analyze(prog)

        ir_text = emit_llvm_ir(prog)
        self.assertIn('; ModuleID = "math_ir"', ir_text)
        self.assertIn("define i64 @add_mul(i64 %a.arg, i64 %b.arg)", ir_text)
        self.assertIn("add i64", ir_text)
        self.assertIn("mul i64", ir_text)
        self.assertIn("define i32 @main()", ir_text)

    def test_native_aot_beats_python_on_compute_benchmark(self):
        bench_file = (
            Path(__file__).resolve().parent.parent / "examples" / "benchmarks" / "compute_bench.obs"
        )
        self.assertTrue(bench_file.is_file())

        with tempfile.TemporaryDirectory() as tmp:
            out_bin = os.path.join(tmp, "compute_bench")
            rc = cli_main(["build", str(bench_file), "--native", "--opt", "O3", "-o", out_bin])
            self.assertEqual(rc, 0)

            t0 = time.perf_counter()
            proc = subprocess.run([out_bin], capture_output=True, text=True, check=True)
            native_ms = (time.perf_counter() - t0) * 1000.0

            self.assertIn("Primes <= 100000: 9592", proc.stdout)
            self.assertIn("Checksum(2M): 995993145", proc.stdout)

            # Equivalent Python 3 workload for direct honest comparison
            py_code = """
def is_prime(n):
    if n < 2: return False
    if n == 2: return True
    if n % 2 == 0: return False
    d = 3
    while d * d <= n:
        if n % d == 0: return False
        d += 2
    return True
primes = sum(1 for n in range(2, 100001) if is_prime(n))
acc = 0
for i in range(1, 2000001):
    acc = (acc + (i * i) % 997) % 1000000007
print(f"Primes <= 100000: {primes}")
print(f"Checksum(2M): {acc}")
"""
            t1 = time.perf_counter()
            py_proc = subprocess.run([sys.executable, "-c", py_code], capture_output=True, text=True, check=True)
            py_ms = (time.perf_counter() - t1) * 1000.0

            self.assertEqual(proc.stdout.strip(), py_proc.stdout.strip())
            # Native AOT -O3 must be dramatically faster than Python 3
            self.assertLess(native_ms * 5.0, py_ms, f"Expected Native ({native_ms:.1f}ms) >>5x faster than Python ({py_ms:.1f}ms)")


class TestPackageManagerAndLockfile(unittest.TestCase):
    """Verifies obstacle.toml, SHA-256 obstacle.lock, tamper verification, and ModuleResolver integration."""

    def test_pkg_add_install_import_and_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib_dir = Path(tmp) / "vec_kit"
            (lib_dir / "src").mkdir(parents=True)
            (lib_dir / "obstacle.toml").write_text(
                '[package]\nname = "vec_kit"\nversion = "1.2.0"\nentry = "src/vec_kit.obs"\n',
                encoding="utf-8",
            )
            (lib_dir / "src" / "vec_kit.obs").write_text(
                "module vec_kit\n\naction dot2(ax: Int, ay: Int, bx: Int, by: Int) -> Int:\n    return ax * bx + ay * by\n",
                encoding="utf-8",
            )

            app_dir = Path(tmp) / "my_app"
            (app_dir / "src").mkdir(parents=True)
            main_file = app_dir / "src" / "main.obs"
            main_file.write_text(
                'module my_app\nimport vec_kit\n\nstore d = vec_kit.dot2(3, 4, 5, 6)\nshow("Dot: " + str(d))\n',
                encoding="utf-8",
            )

            pm = PackageManager(str(app_dir))
            pm.init_manifest(name="my_app")
            add_info = pm.add_dependency("vec_kit", str(lib_dir))
            self.assertEqual(add_info["version"], "1.2.0")
            self.assertTrue((app_dir / "obstacle.lock").is_file())

            ok, issues = pm.verify_lockfile()
            self.assertTrue(ok, issues)

            # Execute app importing the installed package via standard compile_and_run_source!
            res = compile_and_run_source(
                main_file.read_text(encoding="utf-8"),
                filename="main.obs",
                filepath=str(main_file),
            )
            self.assertTrue(res["success"], res["diagnostics"])
            self.assertEqual(res["execution"]["stdout"], ["Dot: 39"])

            # Tamper with installed package file -> verify_lockfile must fail!
            installed_obs = app_dir / ".obstacle" / "packages" / "vec_kit" / "src" / "vec_kit.obs"
            installed_obs.write_text(installed_obs.read_text(encoding="utf-8") + "\n# tampered\n", encoding="utf-8")
            ok_after, issues_after = pm.verify_lockfile()
            self.assertFalse(ok_after)
            self.assertTrue(any("Integrity mismatch" in msg for msg in issues_after))

            # Remove package cleanly
            pm.remove_dependency("vec_kit")
            listed = pm.list_dependencies()
            self.assertEqual(listed["dependencies"], [])


if __name__ == "__main__":
    unittest.main()
