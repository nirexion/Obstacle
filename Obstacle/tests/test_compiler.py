"""Automated acceptance, OBIR VM, and CLI tests for OBSTACLE Parser, Type System, OBIR, and Runtime."""

import os
import tempfile
import unittest
from cli.obs import compile_and_run_source, main as obs_cli_main


class TestObstacleCompilerPipeline(unittest.TestCase):
    def test_acceptance_sum_program(self) -> None:
        source = (
            "let x: Int = 10\n"
            "let y: Int = 20\n"
            "\n"
            "print(x + y)\n"
        )
        res = compile_and_run_source(source, filename="acceptance_sum.obs")
        self.assertTrue(res["success"], msg=res["diagnostics"])
        self.assertTrue(res["execution"]["executed_ir"])
        self.assertEqual(res["execution"]["output_text"], "30")

    def test_acceptance_factorial_program(self) -> None:
        source = (
            "fn factorial(n: Int) -> Int:\n"
            "    if n <= 1:\n"
            "        return 1\n"
            "\n"
            "    return n * factorial(n - 1)\n"
            "\n"
            "print(factorial(5))\n"
        )
        res = compile_and_run_source(source, filename="factorial.obs")
        self.assertTrue(res["success"], msg=res["diagnostics"])
        self.assertTrue(res["execution"]["executed_ir"])
        self.assertEqual(res["execution"]["output_text"], "120")

    def test_acceptance_loop_program(self) -> None:
        source = (
            "for i in range(5):\n"
            "    print(i)\n"
        )
        res = compile_and_run_source(source, filename="loops.obs")
        self.assertTrue(res["success"], msg=res["diagnostics"])
        self.assertEqual(res["execution"]["stdout"], ["0", "1", "2", "3", "4"])

    def test_hello_world_module_and_custom_type(self) -> None:
        source = (
            "module HelloWorld\n"
            "\n"
            "type User:\n"
            "    name: String\n"
            "    age: Int\n"
            "\n"
            "fn main() -> Void:\n"
            '    let u: User = User("Nirexion", 19)\n'
            '    mut score: Int = 100\n'
            "    score = score + 50\n"
            "    if score >= 100:\n"
            '        print("Welcome " + u.name + " score=" + str(score))\n'
            "\n"
            "main()\n"
        )
        res = compile_and_run_source(source, filename="hello.obs")
        self.assertTrue(res["success"], msg=res["diagnostics"])
        self.assertEqual(res["execution"]["output_text"], "Welcome Nirexion score=150")
        self.assertIn("DEF_TYPE", res["obir"]["text"])

    def test_operator_precedence_and_nested_blocks(self) -> None:
        source = (
            "let a: Int = 2 + 3 * 4\n"
            "let b: Int = (2 + 3) * 4\n"
            "let c: Int = 2 * 3 ** 2\n"
            "print(str(a) + \",\" + str(b) + \",\" + str(c))\n"
        )
        res = compile_and_run_source(source, filename="prec.obs")
        self.assertTrue(res["success"], msg=res["diagnostics"])
        self.assertEqual(res["execution"]["output_text"], "14,20,18")

    def test_tensor_operations(self) -> None:
        source = (
            "let a: Tensor = tensor([1.0, 2.0, 3.0])\n"
            "let b: Tensor = tensor([4.0, 5.0, 6.0])\n"
            "let c: Tensor = a + b\n"
            "let dot: Float64 = a @ b\n"
            "print(c)\n"
            "print(dot)\n"
        )
        res = compile_and_run_source(source, filename="tensor.obs")
        self.assertTrue(res["success"], msg=res["diagnostics"])
        self.assertEqual(res["execution"]["stdout"], ["Tensor([5, 7, 9])", "32.0"])

    def test_reject_immutable_reassignment(self) -> None:
        source = (
            "let score: Int = 100\n"
            "score = 150\n"
        )
        res = compile_and_run_source(source, filename="immut.obs")
        self.assertFalse(res["success"])
        self.assertEqual(res["diagnostics"][0]["stage"], "Semantic")
        self.assertIn("immutable binding 'score'", res["diagnostics"][0]["message"])

    def test_reject_missing_return_in_typed_function(self) -> None:
        source = (
            "fn bad_fn(x: Int) -> Int:\n"
            "    let y: Int = x + 1\n"
        )
        res = compile_and_run_source(source, filename="noreturn.obs")
        self.assertFalse(res["success"])
        self.assertEqual(res["diagnostics"][0]["stage"], "Semantic")
        self.assertIn("has no 'return' statement", res["diagnostics"][0]["message"])

    def test_reject_incompatible_types(self) -> None:
        source = 'let age: Int = "nineteen"\n'
        res = compile_and_run_source(source, filename="types.obs")
        self.assertFalse(res["success"])
        self.assertEqual(res["diagnostics"][0]["stage"], "Semantic")
        self.assertIn("Type mismatch", res["diagnostics"][0]["message"])

    def test_reject_undefined_variable(self) -> None:
        source = "print(unknown_var + 1)\n"
        res = compile_and_run_source(source, filename="undef.obs")
        self.assertFalse(res["success"])
        self.assertEqual(res["diagnostics"][0]["stage"], "Semantic")
        self.assertIn("Undefined identifier 'unknown_var'", res["diagnostics"][0]["message"])

    def test_reject_invalid_syntax(self) -> None:
        source = "fn broken(a: Int -> Int:\n    return a\n"
        res = compile_and_run_source(source, filename="syntax.obs")
        self.assertFalse(res["success"])
        self.assertEqual(res["diagnostics"][0]["stage"], "Parse")

    def test_runtime_division_by_zero_in_obir_vm(self) -> None:
        source = (
            "let a: Int = 10\n"
            "let b: Int = 0\n"
            "print(a / b)\n"
        )
        res = compile_and_run_source(source, filename="divzero.obs")
        self.assertFalse(res["success"])
        self.assertEqual(res["diagnostics"][0]["stage"], "Runtime")
        self.assertEqual(res["diagnostics"][0]["line"], 3)
        self.assertIn("Division by zero", res["diagnostics"][0]["message"])

    def test_cli_check_and_build_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            src_path = os.path.join(tmpdir, "sample.obs")
            obir_path = os.path.join(tmpdir, "sample.obir")
            with open(src_path, "w", encoding="utf-8") as f:
                f.write('let msg: String = "OBIR Built"\nprint(msg)\n')

            check_code = obs_cli_main(["check", src_path])
            self.assertEqual(check_code, 0)

            build_code = obs_cli_main(["build", src_path, "-o", obir_path])
            self.assertEqual(build_code, 0)
            self.assertTrue(os.path.isfile(obir_path))

            run_obir_code = obs_cli_main(["run", obir_path])
            self.assertEqual(run_obir_code, 0)


if __name__ == "__main__":
    unittest.main()
