"""Command-line interface (`obs`) for the OBSTACLE programming language."""

import argparse
import json
import os
import sys
import unittest
from typing import Any, Dict

from compiler import __version__
from compiler.diagnostics.errors import ObstacleError
from compiler.ir.obir import OBIRGenerator
from compiler.lexer.lexer import Lexer
from compiler.parser.parser import Parser
from compiler.semantic.analyzer import SemanticAnalyzer
from runtime.interpreter import Interpreter


def compile_and_run_source(
    source: str,
    filename: str = "<input>",
    execute: bool = True,
) -> Dict[str, Any]:
    """Runs the full OBSTACLE pipeline (Lexer -> Parser -> Semantic -> OBIR -> Runtime) and returns structured output."""
    result: Dict[str, Any] = {
        "success": False,
        "filename": filename,
        "tokens": [],
        "ast": None,
        "symbols": [],
        "obir": None,
        "execution": None,
        "diagnostics": [],
    }
    try:
        lexer = Lexer(source, filename=filename)
        tokens = lexer.tokenize()
        result["tokens"] = [t.to_dict() for t in tokens]

        parser = Parser(tokens, source=source, filename=filename)
        program = parser.parse()
        result["ast"] = program.to_dict()

        analyzer = SemanticAnalyzer(source=source, filename=filename)
        symbols = analyzer.analyze(program)
        result["symbols"] = [s.to_dict() for s in symbols]

        obir_gen = OBIRGenerator()
        obir_mod = obir_gen.generate(program)
        result["obir"] = obir_mod.to_dict()

        if execute:
            interpreter = Interpreter(source=source, filename=filename)
            exec_res = interpreter.execute(program)
            result["execution"] = exec_res.to_dict()

        result["success"] = True
    except ObstacleError as err:
        result["diagnostics"].append(err.to_dict())
    except Exception as exc:
        result["diagnostics"].append(
            {
                "stage": "Internal",
                "message": str(exc),
                "line": 1,
                "column": 1,
                "formatted": f"[InternalError] {exc}",
            }
        )
    return result


def main(argv: Any = None) -> int:
    parser = argparse.ArgumentParser(
        prog="obs",
        description="OBSTACLE (.obs) Programming Language Compiler & Runtime CLI",
    )
    parser.add_argument("--version", action="store_true", help="Print OBSTACLE compiler version")
    subparsers = parser.add_subparsers(dest="command")

    run_p = subparsers.add_parser("run", help="Compile and execute an .obs source file")
    run_p.add_argument("file", help="Path to .obs file")
    run_p.add_argument("--json", action="store_true", help="Emit JSON pipeline report")

    inspect_p = subparsers.add_parser("inspect", help="Inspect tokens, AST, symbol table, and OBIR for an .obs file")
    inspect_p.add_argument("file", help="Path to .obs file")
    inspect_p.add_argument("--json", action="store_true", help="Emit JSON pipeline report")

    subparsers.add_parser("test", help="Run the OBSTACLE automated compiler test suite")

    args = parser.parse_args(argv)

    if args.version:
        print(f"OBSTACLE Compiler (obs) v{__version__} [Generation 1 - Python/OBIR]")
        return 0

    if args.command in ("run", "inspect"):
        filepath = args.file
        if not os.path.isfile(filepath):
            print(f"[CliError] File not found: '{filepath}'", file=sys.stderr)
            return 1
        with open(filepath, "r", encoding="utf-8") as f:
            source = f.read()

        res = compile_and_run_source(
            source,
            filename=os.path.basename(filepath),
            execute=(args.command == "run"),
        )
        if getattr(args, "json", False):
            print(json.dumps(res, indent=2))
            return 0 if res["success"] else 1

        if not res["success"]:
            for d in res["diagnostics"]:
                print(d["formatted"], file=sys.stderr)
            return 1

        if args.command == "run" and res["execution"]:
            out = res["execution"]["output_text"]
            if out:
                print(out)
        elif args.command == "inspect":
            print(f"=== Tokens ({len(res['tokens'])}) ===")
            for t in res["tokens"]:
                print(f"  {t['line']}:{t['column']}  {t['type']:<16} {t['lexeme']}")
            print("\n=== Symbol Table ===")
            for s in res["symbols"]:
                mut_flag = "mut" if s["mutable"] else "let"
                print(f"  [{s['scope']}] {mut_flag} {s['name']}: {s['type']} ({s['kind']})")
            print("\n=== OBIR ===")
            print(res["obir"]["text"])
        return 0

    if args.command == "test":
        tests_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "tests")
        suite = unittest.defaultTestLoader.discover(start_dir=tests_dir, pattern="test_*.py")
        runner = unittest.TextTestRunner(verbosity=2)
        result = runner.run(suite)
        return 0 if result.wasSuccessful() else 1

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
