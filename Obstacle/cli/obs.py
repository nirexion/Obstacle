"""Command-line interface (`obs`) for the OBSTACLE programming language & Generation 1.1 Toolchain."""

from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import sys
import time
import unittest
from typing import Any, Dict, List, Optional

from compiler import __version__
from compiler.diagnostics.errors import ObstacleError
from compiler.formatter.formatter import check_formatted, format_source
from compiler.ir.obir import OBIRGenerator, OBIRModule
from compiler.lexer.lexer import Lexer
from compiler.modules.resolver import ModuleResolver
from compiler.parser.ast_nodes import ImportDecl
from compiler.parser.parser import Parser
from compiler.semantic.analyzer import SemanticAnalyzer
from lsp.server import run_stdio_server
from runtime.debugger import OBIRDebugger
from runtime.interpreter import Interpreter


def compile_and_run_source(
    source: str,
    filename: str = "<input>",
    execute: bool = True,
    filepath: Optional[str] = None,
    search_paths: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Runs the full OBSTACLE pipeline:
    Lexer -> Parser (AST) -> [Multi-File ModuleResolver if imports exist] ->
    Semantic Static Type Checker -> OBIR Generator -> OBIR VM Interpreter.
    """
    t0 = time.perf_counter()
    result: Dict[str, Any] = {
        "success": False,
        "filename": filename,
        "engine": "python-native",
        "tokens": [],
        "ast": None,
        "modules": [],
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

        has_imports = any(isinstance(s, ImportDecl) for s in program.statements)
        if has_imports:
            # Resolve multi-file project relative to filepath or current directory
            effective_path = filepath
            if not effective_path:
                base_dir = (
                    search_paths[0]
                    if search_paths
                    else os.path.join(os.path.dirname(os.path.dirname(__file__)), "examples", "multifile")
                )
                effective_path = os.path.join(base_dir, filename if filename.endswith(".obs") else "main.obs")

            dirs = list(search_paths or [])
            file_dir = os.path.dirname(os.path.abspath(effective_path))
            if file_dir not in dirs:
                dirs.insert(0, file_dir)
            examples_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "examples")
            multifile_dir = os.path.join(examples_dir, "multifile")
            for extra_d in (multifile_dir, examples_dir):
                if os.path.isdir(extra_d) and extra_d not in dirs:
                    dirs.append(extra_d)

            resolver = ModuleResolver(search_paths=dirs)
            proj_res = resolver.compile_project(
                entry_filepath=effective_path,
                entry_source=source,
            )
            result["modules"] = [m.to_dict() for m in proj_res.modules]
            result["symbols"] = [s.to_dict() for s in proj_res.symbols]
            obir_mod = proj_res.obir_module
            result["obir"] = obir_mod.to_dict()
        else:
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
        description="OBSTACLE (.obs) Programming Language Compiler, Toolchain, Formatter, Debugger & LSP CLI",
    )
    parser.add_argument("--version", action="store_true", help="Print OBSTACLE compiler version")
    subparsers = parser.add_subparsers(dest="command", metavar="<command>")

    # obs run
    run_p = subparsers.add_parser(
        "run",
        help="Compile and execute an .obs source file or multi-file project (or execute a compiled .obir artifact)",
    )
    run_p.add_argument("file", help="Path to .obs or .obir file")
    run_p.add_argument("--json", action="store_true", help="Emit JSON pipeline report")

    # obs check
    check_p = subparsers.add_parser(
        "check",
        help="Lex, parse, resolve imports, and statically type-check an .obs file (or validate an .obir file)",
    )
    check_p.add_argument("file", help="Path to .obs or .obir file")
    check_p.add_argument("--json", action="store_true", help="Emit JSON check report")

    # obs build
    build_p = subparsers.add_parser(
        "build",
        help="Compile an .obs source file or multi-file project into a standalone validated OBIR (.obir) artifact",
    )
    build_p.add_argument("file", help="Path to .obs file")
    build_p.add_argument("-o", "--output", help="Output .obir path (defaults to <file>.obir)")

    # obs fmt
    fmt_p = subparsers.add_parser(
        "fmt",
        help="Canonically format .obs source files (or verify formatting with --check)",
    )
    fmt_p.add_argument("files", nargs="*", help="Path(s) to .obs files or directories to format")
    fmt_p.add_argument("--check", action="store_true", help="Check if files are formatted without modifying them")
    fmt_p.add_argument("--stdout", action="store_true", help="Print formatted output to stdout instead of writing in-place")
    fmt_p.add_argument("--stdin", action="store_true", help="Read source code from stdin and write formatted code to stdout")

    # obs debug
    debug_p = subparsers.add_parser(
        "debug",
        help="Launch the OBIR-level debugger on an .obs or .obir file",
    )
    debug_p.add_argument("file", help="Path to .obs or .obir file")
    debug_p.add_argument("-b", "--break-line", action="append", type=int, default=[], help="Set initial line breakpoint(s)")
    debug_p.add_argument("-c", "--commands", help="Semicolon-separated debugger commands to run non-interactively (e.g. 'b 4; c; vars; bt')")
    debug_p.add_argument("--json", action="store_true", help="Emit JSON debugger snapshot trace")

    # obs lsp
    lsp_p = subparsers.add_parser(
        "lsp",
        help="Start the OBSTACLE Language Server Protocol (LSP) JSON-RPC server over stdio",
    )
    lsp_p.add_argument("--workspace", help="Optional workspace root directory", default=None)

    # obs inspect
    inspect_p = subparsers.add_parser(
        "inspect",
        help="Inspect tokens, AST, symbol table, and OBIR instructions for an .obs file",
    )
    inspect_p.add_argument("file", help="Path to .obs file")
    inspect_p.add_argument("--json", action="store_true", help="Emit JSON pipeline report")

    # obs test
    subparsers.add_parser("test", help="Run the OBSTACLE automated compiler and toolchain test suite")

    args = parser.parse_args(argv)

    if args.version:
        print(f"OBSTACLE Compiler (obs) v{__version__} [Generation 1.1 - Python/OBIR VM & Toolchain]")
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
            filepath=os.path.abspath(filepath),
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
            filepath=os.path.abspath(filepath),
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
        mod_info = f", Modules ({len(res['modules'])} linked)" if res.get("modules") else ""
        print(
            f"[OK] {os.path.basename(filepath)}: "
            f"Lexer ({len(res['tokens'])} tokens), "
            f"Parser ({stmt_count} top-level AST nodes){mod_info}, "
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
            filepath=os.path.abspath(filepath),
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

    if args.command == "fmt":
        if args.stdin:
            raw_stdin = sys.stdin.read()
            try:
                formatted = format_source(raw_stdin, filename="<stdin>")
                if args.check:
                    if raw_stdin.replace("\r\n", "\n") != formatted:
                        print("[FormatCheck] <stdin> would be reformatted.", file=sys.stderr)
                        return 1
                    return 0
                sys.stdout.write(formatted)
                return 0
            except ObstacleError as err:
                print(err.format_diagnostic(), file=sys.stderr)
                return 1

        target_files: List[Path] = []
        for item in args.files:
            p = Path(item)
            if p.is_dir():
                target_files.extend(sorted(p.rglob("*.obs")))
            elif p.is_file():
                target_files.append(p)
            else:
                print(f"[CliError] File or directory not found: '{item}'", file=sys.stderr)
                return 1

        if not target_files:
            print("[CliError] Provide one or more .obs files or use --stdin", file=sys.stderr)
            return 1

        unformatted_count = 0
        for fpath in target_files:
            raw = fpath.read_text(encoding="utf-8")
            try:
                is_clean, formatted = check_formatted(raw, filename=fpath.name)
            except ObstacleError as err:
                print(err.format_diagnostic(), file=sys.stderr)
                return 1

            if args.check:
                if not is_clean:
                    unformatted_count += 1
                    print(f"[FormatCheck] '{fpath}' needs formatting.", file=sys.stderr)
                else:
                    print(f"[FormatOK] '{fpath}' is canonically formatted.")
            elif args.stdout:
                sys.stdout.write(formatted)
            else:
                if not is_clean:
                    fpath.write_text(formatted, encoding="utf-8")
                    print(f"[Formatted] '{fpath}'")
                else:
                    print(f"[Unchanged] '{fpath}'")

        return 1 if (args.check and unformatted_count > 0) else 0

    if args.command == "debug":
        filepath = args.file
        if not os.path.isfile(filepath):
            print(f"[CliError] File not found: '{filepath}'", file=sys.stderr)
            return 1

        raw_content = Path(filepath).read_text(encoding="utf-8")
        try:
            if filepath.endswith(".obir"):
                obir_mod = OBIRModule.deserialize(raw_content, filename=os.path.basename(filepath))
                dbg = OBIRDebugger(obir_module=obir_mod, source="", filename=os.path.basename(filepath))
            else:
                res = compile_and_run_source(
                    raw_content,
                    filename=os.path.basename(filepath),
                    execute=False,
                    filepath=os.path.abspath(filepath),
                )
                if not res["success"]:
                    for d in res["diagnostics"]:
                        print(d["formatted"], file=sys.stderr)
                    return 1
                obir_mod = OBIRModule.from_dict(res["obir"], filename=os.path.basename(filepath))
                dbg = OBIRDebugger(obir_module=obir_mod, source=raw_content, filename=os.path.basename(filepath))
        except ObstacleError as err:
            print(err.format_diagnostic(), file=sys.stderr)
            return 1

        for bp_line in args.break_line:
            dbg.set_line_breakpoint(bp_line)

        trace_snapshots: List[dict] = [dbg.get_snapshot().to_dict()]

        if args.commands:
            cmds = [c.strip() for c in args.commands.split(";") if c.strip()]
            for c in cmds:
                snap = dbg.execute_command(c)
                trace_snapshots.append(snap)
        elif not sys.stdin.isatty():
            # Non-interactive fallback: continue execution
            snap = dbg.continue_execution().to_dict()
            trace_snapshots.append(snap)
        else:
            print(f"OBSTACLE OBIR Debugger v{__version__} — target: {os.path.basename(filepath)}")
            print("Commands: b <line>, s (step into), n (step over), finish (step out), c (continue), vars, bt, error, q (quit)")
            while True:
                cur = dbg.get_snapshot()
                print(f"[{cur.state}] {cur.current_frame} L{cur.line} (pc={cur.pc}): {cur.instruction}")
                try:
                    user_in = input("(obs-dbg) ").strip()
                except EOFError:
                    break
                if user_in in ("q", "quit", "exit"):
                    break
                snap = dbg.execute_command(user_in)
                if "command_output" in snap:
                    print(snap["command_output"])

        if args.json:
            print(json.dumps({"snapshots": trace_snapshots, "final": trace_snapshots[-1]}, indent=2))
        elif args.commands or not sys.stdin.isatty():
            final = trace_snapshots[-1]
            print(
                f"[DEBUG {final['state'].upper()}] frame={final['current_frame']} "
                f"line={final['line']} pc={final['pc']} inst='{final['instruction']}' "
                f"steps={final['step_count']}"
            )
            if final["locals"]:
                locals_summary = ", ".join(f"{k}={v['value']}" for k, v in final["locals"].items())
                print(f"  Locals: {locals_summary}")
            if final["runtime_error"]:
                print(f"  Trapped Error: {final['runtime_error']['formatted']}")
            if final["stdout"]:
                print("  Stdout:\n    " + "\n    ".join(final["stdout"]))
        return 0

    if args.command == "lsp":
        return run_stdio_server(workspace_root=args.workspace)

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
            filepath=os.path.abspath(filepath),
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
