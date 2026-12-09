"""Command-line interface (`obs`) for the OBSTACLE programming language."""

import argparse
import json
import os
import sys
import time
import unittest
from typing import Any, Dict

from compiler import __version__
from compiler.diagnostics.errors import ObstacleError
from compiler.ir.obir import OBIRGenerator, OBIRModule
from compiler.lexer.lexer import Lexer
from compiler.parser.parser import Parser
from compiler.semantic.analyzer import SemanticAnalyzer
from runtime.interpreter import Interpreter


def compile_and_run_source(
    source: str,
    filename: str = "<input>",
    execute: bool = True,
) -> Dict[str, Any]:
    """
    Runs the full OBSTACLE pipeline:
    Lexer -> Parser (AST) -> Semantic Static Type Checker -> OBIR Generator -> OBIR VM Interpreter.
    """
    t0 = time.perf_counter()
    result: Dict[str, Any] = {
        "success": False,
        "filename": filename,
        "engine": "python-native",
        "tokens": [],
        "ast": None,
        "symbols": [],
        "obir": None,
        "execution": None,
        "diagnostics": [],
        "durationMs": 0.0,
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
            exec_res = interpreter.execute_obir(obir_mod)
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
                "filename": filename,
                "formatted": f"[InternalError] {exc}",
            }
        )
    result["durationMs"] = round((time.perf_counter() - t0) * 1000.0, 2)
    return result


def main(argv: Any = None) -> int:
    parser = argparse.ArgumentParser(
        prog="obs",
        description="OBSTACLE (.obs) Programming Language Compiler, Type Checker, OBIR Builder & Runtime CLI",
    )
    parser.add_argument("--version", action="store_true", help="Print OBSTACLE compiler version")
    subparsers = parser.add_subparsers(dest="command", metavar="<command>")

    run_p = subparsers.add_parser(
        "run",
        help="Compile and execute an .obs source file (or validate and execute a compiled .obir artifact)",
    )
    run_p.add_argument("file", help="Path to .obs or .obir file")
    run_p.add_argument("--json", action="store_true", help="Emit JSON pipeline report")

    check_p = subparsers.add_parser(
        "check",
        help="Lex, parse, and statically type-check an .obs file (or validate an .obir file) without executing it",
    )
    check_p.add_argument("file", help="Path to .obs or .obir file")
    check_p.add_argument("--json", action="store_true", help="Emit JSON check report")

    build_p = subparsers.add_parser(
        "build",
        help="Compile an .obs source file into a validated, typed OBIR (.obir) artifact",
    )
    build_p.add_argument("file", help="Path to .obs file")
    build_p.add_argument("-o", "--output", help="Output .obir path (defaults to <file>.obir)")

    inspect_p = subparsers.add_parser(
        "inspect",
        help="Inspect tokens, AST, symbol table, and OBIR instructions for an .obs file",
    )
    inspect_p.add_argument("file", help="Path to .obs file")
    inspect_p.add_argument("--json", action="store_true", help="Emit JSON pipeline report")

    subparsers.add_parser("test", help="Run the OBSTACLE automated compiler test suite")

    args = parser.parse_args(argv)

    if args.version:
        print(f"OBSTACLE Compiler (obs) v{__version__} [Generation 1 - Python/OBIR VM]")
        return 0

    if args.command == "run":
        filepath = args.file
        if not os.path.isfile(filepath):
            print(f"[CliError] File not found: '{filepath}'", file=sys.stderr)
            return 1

        if filepath.endswith(".obir"):
            with open(filepath, "r", encoding="utf-8") as f:
                raw_content = f.read()
            try:
                obir_mod = OBIRModule.deserialize(raw_content, filename=os.path.basename(filepath))
                vm = Interpreter(filename=os.path.basename(filepath))
                exec_res = vm.execute_obir(obir_mod)
                if exec_res.output_text:
                    print(exec_res.output_text)
                return 0
            except ObstacleError as err:
                print(err.format_diagnostic(), file=sys.stderr)
                return 1

        with open(filepath, "r", encoding="utf-8") as f:
            source = f.read()

        res = compile_and_run_source(
            source,
            filename=os.path.basename(filepath),
            execute=True,
        )
        if getattr(args, "json", False):
            print(json.dumps(res, indent=2))
            return 0 if res["success"] else 1

        if not res["success"]:
            for d in res["diagnostics"]:
                print(d["formatted"], file=sys.stderr)
            return 1

        if res["execution"]:
            out = res["execution"]["output_text"]
            if out:
                print(out)
        return 0

    if args.command == "check":
        filepath = args.file
        if not os.path.isfile(filepath):
            print(f"[CliError] File not found: '{filepath}'", file=sys.stderr)
            return 1

        if filepath.endswith(".obir"):
            with open(filepath, "r", encoding="utf-8") as f:
                raw_content = f.read()
            try:
                obir_mod = OBIRModule.deserialize(raw_content, filename=os.path.basename(filepath))
                print(
                    f"[OK] {os.path.basename(filepath)}: Validated OBIR v{obir_mod.obir_version} module '{obir_mod.name}' "
                    f"({len(obir_mod.instructions)} instructions, {len(obir_mod.functions)} functions, "
                    f"{len(obir_mod.types)} custom types) — 0 errors."
                )
                return 0
            except ObstacleError as err:
                print(err.format_diagnostic(), file=sys.stderr)
                return 1

        with open(filepath, "r", encoding="utf-8") as f:
            source = f.read()

        res = compile_and_run_source(
            source,
            filename=os.path.basename(filepath),
            execute=False,
        )
        if getattr(args, "json", False):
            print(json.dumps(res, indent=2))
            return 0 if res["success"] else 1

        if not res["success"]:
            for d in res["diagnostics"]:
                print(d["formatted"], file=sys.stderr)
            return 1

        non_builtin = [s for s in res["symbols"] if s["kind"] != "builtin"]
        stmt_count = len(res["ast"]["statements"]) if res["ast"] else 0
        obir_count = len(res["obir"]["instructions"]) if res["obir"] else 0
        print(
            f"[OK] {os.path.basename(filepath)}: "
            f"Lexer ({len(res['tokens'])} tokens), "
            f"Parser ({stmt_count} top-level AST nodes), "
            f"Type Checker ({len(non_builtin)} user symbols verified), "
            f"OBIR ({obir_count} instructions) — 0 errors."
        )
        return 0

    if args.command == "build":
        filepath = args.file
        if not os.path.isfile(filepath):
            print(f"[CliError] File not found: '{filepath}'", file=sys.stderr)
            return 1
        with open(filepath, "r", encoding="utf-8") as f:
            source = f.read()

        res = compile_and_run_source(
            source,
            filename=os.path.basename(filepath),
            execute=False,
        )
        if not res["success"]:
            for d in res["diagnostics"]:
                print(d["formatted"], file=sys.stderr)
            return 1

        out_path = args.output
        if not out_path:
            base, _ = os.path.splitext(filepath)
            out_path = f"{base}.obir"

        obir_mod = OBIRModule.from_dict(res["obir"], filename=os.path.basename(filepath))
        artifact_text = obir_mod.serialize()
        with open(out_path, "w", encoding="utf-8") as out_f:
            out_f.write(artifact_text)

        print(
            f"[BUILD OK] Compiled '{filepath}' -> '{out_path}' "
            f"({len(obir_mod.instructions)} OBIR instructions, "
            f"{len(obir_mod.functions)} functions, "
            f"{len(obir_mod.types)} custom types)"
        )
        return 0

    if args.command == "inspect":
        filepath = args.file
        if not os.path.isfile(filepath):
            print(f"[CliError] File not found: '{filepath}'", file=sys.stderr)
            return 1
        with open(filepath, "r", encoding="utf-8") as f:
            source = f.read()

        res = compile_and_run_source(
            source,
            filename=os.path.basename(filepath),
            execute=False,
        )
        if getattr(args, "json", False):
            print(json.dumps(res, indent=2))
            return 0 if res["success"] else 1

        if not res["success"]:
            for d in res["diagnostics"]:
                print(d["formatted"], file=sys.stderr)
            return 1

        print(f"=== Tokens ({len(res['tokens'])}) ===")
        for t in res["tokens"]:
            print(f"  {t['line']}:{t['column']}  {t['type']:<16} {t['lexeme']}")
        print("\n=== Symbol Table ===")
        for s in res["symbols"]:
            if s["kind"] == "builtin":
                continue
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
