"""
Phase 3 Verification Suite — OBSTACLE Canonical Formatter (`obs fmt` & `obs fmt --check`).
Verifies consistent 4-space indentation, stable idempotency, comment preservation,
precedence-preserving parenthesization, and zero semantic changes across OBIR and VM execution.
"""

from __future__ import annotations
import unittest
from pathlib import Path

from compiler.formatter.formatter import check_formatted, format_source
from compiler.ir.obir import OBIRGenerator
from compiler.lexer.lexer import Lexer
from compiler.parser.parser import Parser
from runtime.interpreter import Interpreter


def run_obs(source: str) -> list[str]:
    tokens = Lexer(source).tokenize()
    ast = Parser(tokens, source=source).parse()
    obir = OBIRGenerator().generate(ast)
    res = Interpreter(source=source).execute_obir(obir)
    return res.stdout


class TestObstacleFormatter(unittest.TestCase):
    def test_canonical_formatting_and_idempotency(self) -> None:
        messy_source = """module   MessyCalc
import   math_utils
type   Vector2D :
  x :  Float64
  y : Float64
fn   compute(a:Int,b:Int)->Int:
  let base:Int=a+b*2
  mut   acc : Int = ( a + b ) * 2
  if acc>=10:
      acc+=5
  else:
      acc-=1
  return   acc
print(compute(3,4))
"""
        formatted_once = format_source(messy_source, "messy.obs")
        formatted_twice = format_source(formatted_once, "messy.obs")

        # Must be strictly idempotent
        self.assertEqual(formatted_once, formatted_twice)

        # check_formatted must report True on formatted_once and False on messy_source
        is_clean_before, _ = check_formatted(messy_source, "messy.obs")
        is_clean_after, _ = check_formatted(formatted_once, "messy.obs")
        self.assertFalse(is_clean_before)
        self.assertTrue(is_clean_after)

        expected = (
            "module MessyCalc\n"
            "\n"
            "import math_utils\n"
            "\n"
            "type Vector2D:\n"
            "    x: Float64\n"
            "    y: Float64\n"
            "\n"
            "fn compute(a: Int, b: Int) -> Int:\n"
            "    let base: Int = a + b * 2\n"
            "    mut acc: Int = (a + b) * 2\n"
            "    if acc >= 10:\n"
            "        acc += 5\n"
            "    else:\n"
            "        acc -= 1\n"
            "    return acc\n"
            "\n"
            "print(compute(3, 4))\n"
        )
        self.assertEqual(formatted_once, expected)

        # Execution output before and after formatting must be identical
        self.assertEqual(run_obs(messy_source), ["19"])
        self.assertEqual(run_obs(formatted_once), ["19"])

    def test_preserves_standalone_and_inline_comments(self) -> None:
        source_with_comments = (
            "# Header comment\n"
            "module CommentMod\n"
            "\n"
            "# Function comment\n"
            "fn add(x: Int, y: Int) -> Int:\n"
            "    return x + y  # inline comment\n"
            "\n"
            "print(add(10, 20))\n"
        )
        formatted = format_source(source_with_comments)
        self.assertIn("# Header comment", formatted)
        self.assertIn("# Function comment", formatted)
        self.assertIn("return x + y  # inline comment", formatted)
        self.assertEqual(formatted, source_with_comments)

    def test_no_semantic_changes_across_all_valid_examples(self) -> None:
        examples_dir = Path(__file__).resolve().parent.parent / "examples"
        valid_examples = [
            "hello.obs",
            "acceptance_sum.obs",
            "factorial.obs",
            "loops.obs",
            "variables_reassignment.obs",
            "arithmetic_precedence.obs",
            "conditionals.obs",
            "nested_blocks.obs",
        ]
        for name in valid_examples:
            raw = (examples_dir / name).read_text(encoding="utf-8")
            formatted = format_source(raw, filename=name)
            # Re-formatting must be stable
            self.assertEqual(formatted, format_source(formatted, filename=name))
            # Execution output must be 100% identical
            self.assertEqual(run_obs(raw), run_obs(formatted), msg=f"Output changed for {name}")


if __name__ == "__main__":
    unittest.main()
