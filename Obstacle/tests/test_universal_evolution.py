"""Comprehensive conformance & regression tests for OBSTACLE Generation 2 (Universal Language Evolution)."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from cli.obs import compile_and_run_source
from compiler.ir.obir import OBIRModule
from runtime.interpreter import Interpreter

REPO_OBSTACLE_ROOT = Path(__file__).resolve().parent.parent
CLI_PATH = REPO_OBSTACLE_ROOT / "cli" / "obs.py"
TUTORIAL_DIR = REPO_OBSTACLE_ROOT / "examples" / "tutorial"


def _run_cli(args, stdin_text=None):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_OBSTACLE_ROOT)
    return subprocess.run(
        [sys.executable, str(CLI_PATH), *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


class TestUniversalLanguageEvolution(unittest.TestCase):
    def test_v1_declarations_and_mutability_enforcement(self) -> None:
        src = """
store username: Text = "Nirexion"
seal MAX_HEALTH: Int = 100
change health: Int = 80
change health = health + 10
change health += 5
show(username + ":" + str(health) + "/" + str(MAX_HEALTH))
"""
        res = compile_and_run_source(src, filename="decls.obs", execute=True)
        self.assertTrue(res["success"], res["diagnostics"])
        self.assertEqual(res["execution"]["stdout"], ["Nirexion:95/100"])

        # Reassigning immutable `store` binding must fail with E202 + Suggestion
        bad_store = """
store locked = 42
change locked = 99
"""
        bad_res = compile_and_run_source(bad_store, filename="bad_store.obs", execute=False)
        self.assertFalse(bad_res["success"])
        diag = bad_res["diagnostics"][0]
        self.assertEqual(diag["code"], "E202")
        self.assertIn("Suggestion:", diag["formatted"])

    def test_when_otherwise_and_match_statements(self) -> None:
        src = """
action classify(n: Int) -> Text:
    when n < 0:
        return "negative"
    otherwise when n == 0:
        return "zero"
    otherwise:
        return "positive"

show(classify(-5))
show(classify(0))
show(classify(7))

change tag: Text = ""
match 2:
    1 => change tag = "one"
    2 =>
        change tag = "two"
    _ => change tag = "other"
show(tag)

match "unknown":
    "ok" => show("bad")
    otherwise => show("fallback")
"""
        res = compile_and_run_source(src, filename="control.obs", execute=True)
        self.assertTrue(res["success"], res["diagnostics"])
        self.assertEqual(res["execution"]["stdout"], ["negative", "zero", "positive", "two", "fallback"])

    def test_loops_ranges_break_and_continue(self) -> None:
        src = """
change exclusive_sum: Int = 0
for i in 1..5:
    change exclusive_sum += i

change inclusive_sum: Int = 0
for i in 1..=5:
    change inclusive_sum += i

change filtered: Int = 0
for i in 1..=10:
    when i % 2 == 1:
        continue
    when i > 6:
        break
    change filtered += i

change counted: Int = 0
loop 4:
    change counted += 1

change open_loop_val: Int = 0
loop:
    change open_loop_val += 3
    when open_loop_val >= 9:
        break

show(exclusive_sum, inclusive_sum, filtered, counted, open_loop_val)
"""
        res = compile_and_run_source(src, filename="loops.obs", execute=True)
        self.assertTrue(res["success"], res["diagnostics"])
        self.assertEqual(res["execution"]["stdout"], ["10 15 12 4 9"])

        # Negative test: break outside loop must fail cleanly with E207
        bad_break = "break\n"
        bad_res = compile_and_run_source(bad_break, filename="bad_break.obs", execute=False)
        self.assertFalse(bad_res["success"])
        self.assertEqual(bad_res["diagnostics"][0]["code"], "E207")
        self.assertIn("Suggestion:", bad_res["diagnostics"][0]["formatted"])

    def test_actions_defaults_named_args_data_and_obir_roundtrip(self) -> None:
        src = """
data Profile:
    name: Text
    role: Text

action welcome(name: Text, greeting: Text = "Hi", punct: Text = "!"):
    return greeting + " " + name + punct

store p = Profile(role = "Architect", name = "Ada")
show(welcome(p.name))
show(welcome(p.name, greeting = "Hello"))
show(welcome(p.name, punct = ".", greeting = "Greetings"))
show(p.name + " - " + p.role)
"""
        res = compile_and_run_source(src, filename="actions.obs", execute=True)
        self.assertTrue(res["success"], res["diagnostics"])
        expected = ["Hi Ada!", "Hello Ada!", "Greetings Ada.", "Ada - Architect"]
        self.assertEqual(res["execution"]["stdout"], expected)

        # Verify OBIR serialization & deserialization preserves default parameters
        obir_mod = OBIRModule.from_dict(res["obir"], filename="actions.obs")
        raw = obir_mod.serialize()
        reloaded = OBIRModule.deserialize(raw, filename="actions.obir")
        vm_res = Interpreter(filename="actions.obir").execute_obir(reloaded)
        self.assertEqual(vm_res.stdout, expected)

    def test_attempt_rescue_ensure_raise_and_try_propagate(self) -> None:
        src = """
action divide_checked(a: Int, b: Int) -> Result:
    when b == 0:
        return Err("cannot divide by zero")
    return Ok(a / b)

action double_quotient(a: Int, b: Int) -> Result:
    store q = divide_checked(a, b)?
    return Ok(q * 2)

store r1 = double_quotient(20, 4)
store r2 = double_quotient(20, 0)
show(is_ok(r1), unwrap(r1))
show(is_err(r2), unwrap_or(r2, -1))

store opt_val = Some(42)
store opt_none = None
show(is_some(opt_val), unwrap(opt_val))
show(is_none(opt_none), unwrap_or(opt_none, 99))

change log: Text = ""
attempt:
    change log = log + "try>"
    raise "boom"
rescue err:
    change log = log + "rescue:" + err.message + ">"
ensure:
    change log = log + "ensure"
show(log)

# Catch runtime division by zero inside attempt/rescue
attempt:
    store crash = 10 / 0
    show(crash)
rescue e:
    show("caught:" + e.message)
"""
        res = compile_and_run_source(src, filename="errors.obs", execute=True)
        self.assertTrue(res["success"], res["diagnostics"])
        self.assertEqual(
            res["execution"]["stdout"],
            [
                "true 10",
                "true -1",
                "true 42",
                "true 99",
                "try>rescue:boom>ensure",
                "caught:Division by zero",
            ],
        )

    def test_cast_expressions_and_beginner_diagnostics(self) -> None:
        src = """
store f: Float64 = 7 as Float64
store i: Int = 3.9 as Int
store t: Text = 123 as Text
show(f, i, t, typeof(t))
"""
        res = compile_and_run_source(src, filename="casts.obs", execute=True)
        self.assertTrue(res["success"], res["diagnostics"])
        self.assertEqual(res["execution"]["stdout"], ["7.0 3 123 Text"])

        # Beginner-friendly E204 error for Text + Int
        bad_concat = 'store msg = "Score: " + 10\n'
        c_res = compile_and_run_source(bad_concat, filename="concat.obs", execute=False)
        self.assertFalse(c_res["success"])
        self.assertEqual(c_res["diagnostics"][0]["code"], "E204")
        self.assertIn("str(", c_res["diagnostics"][0]["suggestion"])

        # Beginner-friendly E203 close-match typo suggestion
        bad_typo = """
store username = "Ada"
show(usernam)
"""
        t_res = compile_and_run_source(bad_typo, filename="typo.obs", execute=False)
        self.assertFalse(t_res["success"])
        self.assertEqual(t_res["diagnostics"][0]["code"], "E203")
        self.assertIn("Did you mean 'username'", t_res["diagnostics"][0]["suggestion"])

    def test_stdlib_modules_and_io_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sample_file = str((Path(tmp) / "note.txt").resolve()).replace("\\", "/")
            src = f"""
import std.core
import std.collections
import std.math
import std.text
import std.json
import std.io

assert_eq(factorial(6), 720)
assert_eq(gcd(48, 18), 6)
assert_true(is_even(42))
assert_eq(clamp_int(150, 0, 100), 100)
assert_eq(list_sum_ints([1, 2, 3, 4]), 10)
assert_eq(list_count_greater([1, 5, 9, 2], 4), 2)
assert_eq(capitalize_word("  oBSTACLE "), "Obstacle")
assert_eq(pad_left("7", 3, "0"), "007")
assert_eq(slugify("Hello Universal Language"), "hello-universal-language")

change tbl = map_new()
map_set(tbl, "lang", "OBSTACLE")
assert_eq(map_get_or(tbl, "lang", ""), "OBSTACLE")
assert_eq(map_get_or(tbl, "missing", "default"), "default")
store encoded = to_json(tbl)
assert_true(is_valid_json(encoded))
store decoded = unwrap(parse_json_safe(encoded))
assert_eq(map_get(decoded, "lang"), "OBSTACLE")

store w_res = write_file_safe("{sample_file}", "line1\\nline2")
assert_true(is_ok(w_res))
assert_true(io_file_exists("{sample_file}"))
store r_res = read_file_safe("{sample_file}")
assert_eq(unwrap(r_res), "line1\\nline2")
store lines = read_lines("{sample_file}")
assert_eq(len(lines), 2)
assert_true(io_delete_file("{sample_file}"))
show("STDLIB_OK")
"""
            res = compile_and_run_source(src, filename="stdlib_check.obs", execute=True)
            self.assertTrue(res["success"], res["diagnostics"])
            self.assertEqual(res["execution"]["stdout"], ["STDLIB_OK"])

    def test_all_six_beginner_tutorial_files_exact_output(self) -> None:
        expected_outputs = {
            "01_hello.obs": [
                "Hello, OBSTACLE!",
                "Welcome to universal programming.",
            ],
            "02_variables_and_types.obs": [
                "Learner: Maya",
                "Score: 35 / 100",
                "Average: 17.5",
            ],
            "03_control_flow.obs": [
                "Weather: Pleasant",
                "Rank: Silver",
            ],
            "04_loops_and_ranges.obs": [
                "Sum 1..=5 = 15",
                "Even numbers up to 8: 4",
                "Counted loop ticks: 3",
            ],
            "05_actions_and_data.obs": [
                "Welcome, Ada!",
                "Hello, Ada!",
                "Doubled points: 90",
            ],
            "06_collections_and_errors.obs": [
                "Slug: hello-obstacle-world",
                "Words: 3",
                "Factorial 5: 120",
                "Ada score: 98",
                'JSON: {"ada": 98, "linus": 92}',
                "Ratio OK: 75.0",
                "Ratio Err fallback: -1.0",
                "Rescued error: Simulated network timeout",
                "Cleanup complete",
            ],
        }

        for filename, expected_lines in expected_outputs.items():
            fpath = TUTORIAL_DIR / filename
            self.assertTrue(fpath.is_file(), f"Missing tutorial file: {fpath}")
            proc = _run_cli(["run", str(fpath)])
            self.assertEqual(proc.returncode, 0, f"{filename} failed: {proc.stderr}")
            actual_lines = proc.stdout.strip().splitlines()
            self.assertEqual(actual_lines, expected_lines, f"Unexpected output for {filename}")

    def test_cli_new_project_scaffold_and_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proc_new = _run_cli(["new", "starter_app", "--dir", tmp])
            self.assertEqual(proc_new.returncode, 0, proc_new.stderr)
            proj_root = Path(tmp) / "starter_app"
            self.assertTrue((proj_root / "obstacle.toml").is_file())
            self.assertTrue((proj_root / "src" / "main.obs").is_file())
            self.assertTrue((proj_root / "tests" / "test_main.obs").is_file())

            proc_run = _run_cli(["run", str(proj_root / "src" / "main.obs")])
            self.assertEqual(proc_run.returncode, 0, proc_run.stderr)
            self.assertIn("Hello, OBSTACLE Developer!", proc_run.stdout)
            self.assertIn("Sum of 1..=5 is 15", proc_run.stdout)

            proc_test = _run_cli(["run", str(proj_root / "tests" / "test_main.obs")])
            self.assertEqual(proc_test.returncode, 0, proc_test.stderr)
            self.assertIn("All project checks passed!", proc_test.stdout)

    def test_cli_doctor_and_repl_session(self) -> None:
        proc_doc = _run_cli(["doctor", "--json"])
        self.assertEqual(proc_doc.returncode, 0, proc_doc.stderr)
        report = json.loads(proc_doc.stdout)
        self.assertEqual(report["reference_compiler"], "ready")
        self.assertIn("text.obs", report["stdlib_modules"])
        self.assertIn("json.obs", report["stdlib_modules"])

        repl_script = "\n".join(
            [
                "store x = 10",
                "change y = 5",
                "change y += x",
                "show(y)",
                ":vars",
                ":quit",
            ]
        ) + "\n"
        proc_repl = _run_cli(["repl"], stdin_text=repl_script)
        self.assertEqual(proc_repl.returncode, 0, proc_repl.stderr)
        self.assertIn("15", proc_repl.stdout)
        self.assertIn("y = 15", proc_repl.stdout)

    def test_formatter_generation2_idempotency_and_semantic_invariance(self) -> None:
        from compiler.formatter.formatter import ObstacleFormatter, check_formatted

        formatter = ObstacleFormatter()
        for fpath in sorted(TUTORIAL_DIR.glob("*.obs")):
            src = fpath.read_text(encoding="utf-8")
            formatted_once = formatter.format(src, filename=fpath.name, verify_semantics=True)
            is_idempotent, formatted_twice = check_formatted(formatted_once, filename=fpath.name)
            self.assertTrue(is_idempotent, f"Formatter not idempotent on {fpath.name}")
            self.assertEqual(formatted_once, formatted_twice)

        messy_gen2 = (
            'seal LIMIT=10\n'
            'action greet( name:Text,prefix:Text="Hi" )->Text:\n'
            '    when len(name)>0:\n'
            '        return prefix+" "+name\n'
            '    otherwise:\n'
            '        return "Guest"\n'
            'change total=0\n'
            'for i in 1..=3:\n'
            '    change total+=i\n'
            'match total:\n'
            '    6 => show(greet("Ada"))\n'
            '    _ => show("other")\n'
            'attempt:\n'
            '    raise "demo"\n'
            'rescue err:\n'
            '    show(err.message)\n'
            'ensure:\n'
            '    show("done")\n'
        )
        fmt1 = formatter.format(messy_gen2, filename="messy_gen2.obs", verify_semantics=True)
        fmt2 = formatter.format(fmt1, filename="messy_gen2.obs", verify_semantics=True)
        self.assertEqual(fmt1, fmt2)

    def test_static_linter_rules_and_cli(self) -> None:
        from compiler.linter import lint_source

        # All 6 beginner tutorial files should pass with 0 lint warnings
        for fpath in sorted(TUTORIAL_DIR.glob("*.obs")):
            src = fpath.read_text(encoding="utf-8")
            warnings = lint_source(src, filename=fpath.name)
            self.assertEqual(warnings, [], f"Unexpected lint warnings in {fpath.name}: {warnings}")

        # Trigger W101 (unused), W102 (never mutated), W103 (unreachable), W104 (shadow), W105 (self-cmp), W106 (const cond)
        lint_sample = """
action demo(x: Int) -> Int:
    store unused_var = 10
    change never_changed = 20
    when true:
        store never_changed = 99
        show(never_changed)
    when x == x:
        return x + never_changed
        show("unreachable")
    return x + never_changed
"""
        warnings = lint_source(lint_sample, filename="lint_demo.obs")
        codes = {w.code for w in warnings}
        for expected_code in ("W101", "W102", "W103", "W104", "W105", "W106"):
            self.assertIn(expected_code, codes, f"Missing expected lint code {expected_code}; got {warnings}")

        # Verify `obs lint --json --strict` CLI integration
        with tempfile.TemporaryDirectory() as tmp:
            bad_file = Path(tmp) / "warn.obs"
            bad_file.write_text("action check():\n    store unused_val = 42\n", encoding="utf-8")
            proc_strict = _run_cli(["lint", str(bad_file), "--strict", "--json"])
            self.assertEqual(proc_strict.returncode, 1)
            payload = json.loads(proc_strict.stdout)
            self.assertEqual(payload["warning_count"], 1)
            self.assertEqual(payload["warnings"][0]["code"], "W101")

    def test_obir_debugger_generation2_opcodes_and_rescue_unwinding(self) -> None:
        from compiler.ir.obir import OBIRGenerator
        from compiler.lexer.lexer import Lexer
        from compiler.parser.parser import Parser
        from compiler.semantic.analyzer import SemanticAnalyzer
        from runtime.debugger import OBIRDebugger

        src = """
action greet(name: Text, prefix: Text = "Hi") -> Text:
    return prefix + " " + name

change total: Int = 0
for n in 1..=4:
    change total += n

attempt:
    raise "debug_boom"
rescue err:
    show("rescued:" + err.message)
ensure:
    show("sum:" + (total as Text) + "|" + greet("Ada"))
"""
        tokens = Lexer(src, filename="dbg_gen2.obs").tokenize()
        ast = Parser(tokens, source=src, filename="dbg_gen2.obs").parse()
        SemanticAnalyzer(source=src, filename="dbg_gen2.obs").analyze(ast)
        obir = OBIRGenerator().generate(ast)

        dbg = OBIRDebugger(obir, source=src, filename="dbg_gen2.obs")
        res = dbg.continue_execution()
        self.assertEqual(res.reason, "halted")
        self.assertEqual(dbg.stdout, ["rescued:debug_boom", "sum:10|Hi Ada"])

    def test_lsp_generation2_completions_hover_and_diagnostics(self) -> None:
        from lsp.server import ObstacleLanguageServer

        server = ObstacleLanguageServer()
        uri = "file:///tmp/gen2_lsp.obs"
        src = """action add_one(n: Int = 1) -> Int:
    attempt:
        return n + 1
    rescue err:
        show(err.message)
        return 0

store ans = add_one()
show(ans)
"""
        server.handle_message(
            {
                "jsonrpc": "2.0",
                "method": "textDocument/didOpen",
                "params": {"textDocument": {"uri": uri, "version": 1, "text": src}},
            }
        )
        # No diagnostics on valid Gen 2 source
        self.assertEqual(server.documents[uri].diagnostics, [])

        # Completion includes Gen 2 keywords and stdlib builtins
        comp_resp = server.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "textDocument/completion",
                "params": {"textDocument": {"uri": uri}, "position": {"line": 8, "character": 0}},
            }
        )
        labels = {item["label"] for item in comp_resp["result"]["items"]}
        for expected in ("store", "change", "seal", "action", "when", "attempt", "show", "json_parse", "map_new"):
            self.assertIn(expected, labels)

        # Hover on `store` and `ans` and `add_one`
        hover_fn = server.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "textDocument/hover",
                "params": {"textDocument": {"uri": uri}, "position": {"line": 7, "character": 14}},
            }
        )
        self.assertIn("action add_one", hover_fn["result"]["contents"]["value"])

        hover_var = server.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "textDocument/hover",
                "params": {"textDocument": {"uri": uri}, "position": {"line": 8, "character": 6}},
            }
        )
        self.assertIn("store ans: Int", hover_var["result"]["contents"]["value"])


if __name__ == "__main__":
    unittest.main()
