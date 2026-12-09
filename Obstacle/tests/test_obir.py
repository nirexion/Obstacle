from __future__ import annotations
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from compiler.diagnostics.errors import OBIRValidationError, ObstacleRuntimeError
from compiler.ir.obir import (
    OBIRFunction,
    OBIRGenerator,
    OBIRInstruction,
    OBIRModule,
    OBIR_FORMAT_VERSION,
    OBIR_JSON_MARKER,
    OBIR_OPCODE_SPEC,
)
from compiler.lexer.lexer import Lexer
from compiler.parser.parser import Parser
from compiler.semantic.analyzer import SemanticAnalyzer
from runtime.interpreter import ExecutionResult, Interpreter


def compile_source_to_obir(source: str, filename: str = "test.obs") -> OBIRModule:
    tokens = Lexer(source, filename=filename).tokenize()
    ast = Parser(tokens, source=source, filename=filename).parse()
    SemanticAnalyzer(source=source, filename=filename).analyze(ast)
    return OBIRGenerator().generate(ast)


def run_obir_module(mod: OBIRModule, filename: str = "test.obir", source: str = "") -> ExecutionResult:
    return Interpreter(source=source, filename=filename).execute_obir(mod)


class TestOBIRReliability(unittest.TestCase):
    def test_valid_serialization_roundtrip_and_execution(self) -> None:
        source = """module RoundTrip
fn compute(n: Int) -> Int:
    mut acc: Int = 0
    for i in range(n):
        acc = acc + (i * 2)
    return acc

print(compute(5))
"""
        mod = compile_source_to_obir(source, "roundtrip.obs")
        serialized = mod.serialize()
        restored = OBIRModule.deserialize(serialized, "roundtrip.obir")

        self.assertEqual(restored.name, "RoundTrip")
        self.assertEqual(len(restored.functions), 1)
        self.assertIn("compute", restored.functions)
        self.assertEqual(restored.functions["compute"].name, "compute")
        self.assertEqual(len(restored.entry_instructions), len(mod.entry_instructions))

        res_orig = run_obir_module(mod, "roundtrip.obs", source)
        res_restored = run_obir_module(restored, "roundtrip.obir", source)
        self.assertEqual(res_orig.stdout, ["20"])
        self.assertEqual(res_restored.stdout, ["20"])

    def test_reject_empty_and_corrupted_obir(self) -> None:
        with self.assertRaises(OBIRValidationError) as ctx:
            OBIRModule.deserialize("   \n  ", "empty.obir")
        self.assertIn("Empty .obir file", str(ctx.exception))

        with self.assertRaises(OBIRValidationError) as ctx2:
            OBIRModule.deserialize("{corrupted json", "corrupt.obir")
        self.assertIn("Corrupted OBIR JSON payload", str(ctx2.exception))

        with self.assertRaises(OBIRValidationError) as ctx3:
            OBIRModule.deserialize(f"; header\n{OBIR_JSON_MARKER}not valid json", "missing_json.obir")
        self.assertIn("Corrupted OBIR JSON payload", str(ctx3.exception))

    def test_reject_invalid_version_and_metadata(self) -> None:
        valid_mod = compile_source_to_obir('print("ok")\n')
        payload = valid_mod.to_dict()

        bad_version = dict(payload, obir_version="9.9.9")
        with self.assertRaises(OBIRValidationError) as ctx:
            OBIRModule.from_dict(bad_version, "bad_ver.obir")
        self.assertIn("Unsupported OBIR version '9.9.9'", str(ctx.exception))

        bad_module_name = dict(payload, name="")
        with self.assertRaises(OBIRValidationError) as ctx2:
            OBIRModule.from_dict(bad_module_name, "bad_mod.obir")
        self.assertIn("OBIRModule requires a non-empty module 'name'", str(ctx2.exception))

    def test_reject_unknown_opcode(self) -> None:
        mod = OBIRModule(
            name="BadOp",
            entry_instructions=[
                OBIRInstruction(opcode="UNKNOWN_OPCODE", dest="%t0", operands=["1"], line=1),
                OBIRInstruction(opcode="HALT", line=2),
            ],
        )
        with self.assertRaises(OBIRValidationError) as ctx:
            mod.validate("bad_op.obir")
        self.assertIn("Unknown OBIR opcode 'UNKNOWN_OPCODE'", str(ctx.exception))

    def test_reject_destination_register_violations(self) -> None:
        # Missing required destination register on CONST_INT
        mod_missing_dst = OBIRModule(
            name="MissingDst",
            entry_instructions=[
                OBIRInstruction(opcode="CONST_INT", dest=None, operands=["42"], line=1),
                OBIRInstruction(opcode="HALT", line=2),
            ],
        )
        with self.assertRaises(OBIRValidationError) as ctx:
            mod_missing_dst.validate("missing_dst.obir")
        self.assertIn("requires a destination register/label", str(ctx.exception))

        # Unexpected destination register on HALT
        mod_unexpected_dst = OBIRModule(
            name="UnexpectedDst",
            entry_instructions=[
                OBIRInstruction(opcode="HALT", dest="%t0", operands=[], line=1),
            ],
        )
        with self.assertRaises(OBIRValidationError) as ctx2:
            mod_unexpected_dst.validate("unexpected_dst.obir")
        self.assertIn("must not specify a destination register", str(ctx2.exception))

    def test_reject_invalid_operand_counts(self) -> None:
        # ADD requires 2 operands, give 1
        mod_bad_arity = OBIRModule(
            name="BadArity",
            entry_instructions=[
                OBIRInstruction(opcode="CONST_INT", dest="%t0", operands=["10"], line=1),
                OBIRInstruction(opcode="ADD", dest="%t1", operands=["%t0"], line=2),
                OBIRInstruction(opcode="HALT", line=3),
            ],
        )
        with self.assertRaises(OBIRValidationError) as ctx:
            mod_bad_arity.validate("bad_arity.obir")
        self.assertIn("expects 2 operand(s), got 1", str(ctx.exception))

    def test_reject_malformed_literal_operands(self) -> None:
        mod_bad_int = OBIRModule(
            name="BadInt",
            entry_instructions=[
                OBIRInstruction(opcode="CONST_INT", dest="%t0", operands=["not_an_integer"], line=1),
                OBIRInstruction(opcode="HALT", line=2),
            ],
        )
        with self.assertRaises(OBIRValidationError) as ctx:
            mod_bad_int.validate("bad_int.obir")
        self.assertIn("CONST_INT operand 'not_an_integer' is not a valid integer", str(ctx.exception))

        mod_bad_bool = OBIRModule(
            name="BadBool",
            entry_instructions=[
                OBIRInstruction(opcode="CONST_BOOL", dest="%t0", operands=["maybe"], line=1),
                OBIRInstruction(opcode="HALT", line=2),
            ],
        )
        with self.assertRaises(OBIRValidationError) as ctx2:
            mod_bad_bool.validate("bad_bool.obir")
        self.assertIn("CONST_BOOL operand 'maybe' must be 'true' or 'false'", str(ctx2.exception))

    def test_reject_unresolved_and_duplicate_labels(self) -> None:
        mod_unresolved = OBIRModule(
            name="UnresolvedLabel",
            entry_instructions=[
                OBIRInstruction(opcode="JUMP", operands=["L_missing"], line=1),
                OBIRInstruction(opcode="HALT", line=2),
            ],
        )
        with self.assertRaises(OBIRValidationError) as ctx:
            mod_unresolved.validate("unresolved.obir")
        self.assertIn("Unresolved JUMP label 'L_missing'", str(ctx.exception))

        mod_duplicate = OBIRModule(
            name="DuplicateLabel",
            entry_instructions=[
                OBIRInstruction(opcode="LABEL", dest="L_dup", operands=[], line=1),
                OBIRInstruction(opcode="LABEL", dest="L_dup", operands=[], line=2),
                OBIRInstruction(opcode="HALT", line=3),
            ],
        )
        with self.assertRaises(OBIRValidationError) as ctx2:
            mod_duplicate.validate("dup.obir")
        self.assertIn("Duplicate label 'L_dup'", str(ctx2.exception))

    def test_reject_unterminated_instruction_stream(self) -> None:
        mod_no_halt = OBIRModule(
            name="NoHalt",
            entry_instructions=[
                OBIRInstruction(opcode="CONST_INT", dest="%t0", operands=["1"], line=1),
            ],
        )
        with self.assertRaises(OBIRValidationError) as ctx:
            mod_no_halt.validate("no_halt.obir")
        self.assertIn("does not end with a valid terminator (HALT, RET, or RET_VOID)", str(ctx.exception))

    def test_deterministic_execution_across_runs(self) -> None:
        examples_dir = Path(__file__).resolve().parent.parent / "examples"
        for example_name in ("factorial.obs", "nested_blocks.obs", "arithmetic_precedence.obs"):
            source = (examples_dir / example_name).read_text(encoding="utf-8")
            serialized_runs = []
            output_runs = []
            for _ in range(5):
                mod = compile_source_to_obir(source, example_name)
                text = mod.serialize()
                serialized_runs.append(text)
                restored = OBIRModule.deserialize(text, example_name + ".obir")
                res = run_obir_module(restored, example_name, source)
                output_runs.append(res.stdout)

            # Every serialization and execution output must be byte-for-byte identical
            for i in range(1, 5):
                self.assertEqual(serialized_runs[0], serialized_runs[i])
                self.assertEqual(output_runs[0], output_runs[i])

    def test_source_mapped_runtime_diagnostics_from_obir(self) -> None:
        source = """module DiagCheck
let a: Int = 100
let b: Int = 0
let c: Int = a / b
print(c)
"""
        mod = compile_source_to_obir(source, "diag.obs")
        restored = OBIRModule.deserialize(mod.serialize(), "diag.obir")
        with self.assertRaises(ObstacleRuntimeError) as ctx:
            run_obir_module(restored, "diag.obir", source)
        self.assertEqual(ctx.exception.line, 4)
        self.assertIn("Division by zero", ctx.exception.message)

    def test_cli_rejects_malformed_obir_safely(self) -> None:
        obs_root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_obir_path = Path(tmpdir) / "malformed.obir"
            bad_obir_path.write_text(
                f"; OBIR v0.1.0\n{OBIR_JSON_MARKER}"
                + json.dumps({
                    "obir_version": "0.1.0",
                    "name": "Broken",
                    "types": {},
                    "functions": {},
                    "entry_instructions": [
                        {"opcode": "BOGUS_OP", "dest": "%t0", "operands": [], "line": 3, "column": 1}
                    ],
                }),
                encoding="utf-8",
            )
            env = dict(os.environ, PYTHONPATH=str(obs_root))
            proc_check = subprocess.run(
                [sys.executable, "-m", "cli.obs", "check", str(bad_obir_path)],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(proc_check.returncode, 1)
            self.assertIn("[OBIRError]", proc_check.stderr)
            self.assertIn("Unknown OBIR opcode 'BOGUS_OP'", proc_check.stderr)

            proc_run = subprocess.run(
                [sys.executable, "-m", "cli.obs", "run", str(bad_obir_path)],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(proc_run.returncode, 1)
            self.assertIn("[OBIRError]", proc_run.stderr)


if __name__ == "__main__":
    unittest.main()
