"""
Phase 1 Verification Suite — OBSTACLE Language Server Protocol (LSP).
Tests real-time syntax diagnostics, semantic diagnostics, incremental document updates,
autocomplete, hover documentation, go to definition, find references, document symbols,
rename symbols, and workspace symbol search.
"""

from __future__ import annotations
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from lsp.server import ObstacleLanguageServer, path_to_uri


class TestObstacleLSP(unittest.TestCase):
    def setUp(self) -> None:
        self.server = ObstacleLanguageServer()
        self.server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})

    def test_realtime_syntax_and_semantic_diagnostics(self) -> None:
        uri = "file:///workspace/diag_test.obs"
        # 1. Open with a syntax error
        self.server.handle_message(
            {
                "jsonrpc": "2.0",
                "method": "textDocument/didOpen",
                "params": {
                    "textDocument": {
                        "uri": uri,
                        "languageId": "obstacle",
                        "version": 1,
                        "text": "module Broken\nlet x: Int =\n",
                    }
                },
            }
        )
        notif_syntax = self.server.published_notifications[-1]["params"]
        self.assertEqual(notif_syntax["uri"], uri)
        self.assertEqual(len(notif_syntax["diagnostics"]), 1)
        self.assertEqual(notif_syntax["diagnostics"][0]["code"], "Parse")

        # 2. Update with a semantic type mismatch error
        self.server.handle_message(
            {
                "jsonrpc": "2.0",
                "method": "textDocument/didChange",
                "params": {
                    "textDocument": {"uri": uri, "version": 2},
                    "contentChanges": [
                        {"text": 'module Broken\nlet x: Int = "not_an_int"\n'}
                    ],
                },
            }
        )
        notif_sem = self.server.published_notifications[-1]["params"]
        self.assertEqual(len(notif_sem["diagnostics"]), 1)
        self.assertEqual(notif_sem["diagnostics"][0]["code"], "Semantic")
        self.assertIn("expected 'Int', got 'String'", notif_sem["diagnostics"][0]["message"])

        # 3. Fix via incremental range update (replace `"not_an_int"` on line 1, chars 13..25 with `42`)
        self.server.handle_message(
            {
                "jsonrpc": "2.0",
                "method": "textDocument/didChange",
                "params": {
                    "textDocument": {"uri": uri, "version": 3},
                    "contentChanges": [
                        {
                            "range": {
                                "start": {"line": 1, "character": 13},
                                "end": {"line": 1, "character": 25},
                            },
                            "text": "42",
                        }
                    ],
                },
            }
        )
        notif_fixed = self.server.published_notifications[-1]["params"]
        self.assertEqual(notif_fixed["diagnostics"], [])
        self.assertEqual(self.server.documents[uri].source, "module Broken\nlet x: Int = 42\n")

    def test_autocomplete_symbols_members_and_types(self) -> None:
        uri = "file:///workspace/complete.obs"
        source = (
            "module AutoTest\n"
            "type Point:\n"
            "    x: Float64\n"
            "    y: Float64\n"
            "\n"
            "fn distance(p: Point) -> Float64:\n"
            "    return p.x + p.y\n"
            "\n"
            "let pt: Point = Point(3.0, 4.0)\n"
            "pt.\n"
        )
        self.server.on_did_open({"textDocument": {"uri": uri, "version": 1, "text": source}})

        # Member completion on `pt.` (line 9, char 3)
        member_res = self.server.on_completion(
            {"textDocument": {"uri": uri}, "position": {"line": 9, "character": 3}}
        )
        member_labels = {item["label"] for item in member_res["items"]}
        self.assertEqual(member_labels, {"x", "y"})

        # General scope completion on line 8
        general_res = self.server.on_completion(
            {"textDocument": {"uri": uri}, "position": {"line": 8, "character": 0}}
        )
        general_labels = {item["label"] for item in general_res["items"]}
        self.assertIn("distance", general_labels)
        self.assertIn("Point", general_labels)
        self.assertIn("pt", general_labels)
        self.assertIn("print", general_labels)
        self.assertIn("fn", general_labels)

    def test_hover_documentation(self) -> None:
        uri = "file:///workspace/hover.obs"
        source = (
            "module HoverMod\n"
            "fn compute_energy(mass: Float64) -> Float64:\n"
            "    return mass * 9.81\n"
            "\n"
            "let m: Float64 = 10.0\n"
            "print(compute_energy(m))\n"
        )
        self.server.on_did_open({"textDocument": {"uri": uri, "version": 1, "text": source}})

        # Hover over `compute_energy` call on line 5, char 10
        hover_fn = self.server.on_hover(
            {"textDocument": {"uri": uri}, "position": {"line": 5, "character": 10}}
        )
        self.assertIsNotNone(hover_fn)
        self.assertIn("fn compute_energy(mass: Float64) -> Float64", hover_fn["contents"]["value"])

        # Hover over variable `m` on line 5, char 21
        hover_var = self.server.on_hover(
            {"textDocument": {"uri": uri}, "position": {"line": 5, "character": 21}}
        )
        self.assertIsNotNone(hover_var)
        self.assertIn("let m: Float64", hover_var["contents"]["value"])

    def test_go_to_definition_and_find_references(self) -> None:
        uri = "file:///workspace/nav.obs"
        source = (
            "module NavMod\n"
            "fn scale(factor: Int) -> Int:\n"
            "    return factor * 2\n"
            "\n"
            "let base_val: Int = 15\n"
            "let first: Int = scale(base_val)\n"
            "let second: Int = scale(base_val + 1)\n"
        )
        self.server.on_did_open({"textDocument": {"uri": uri, "version": 1, "text": source}})

        # Go to definition of `scale` from call site on line 6 (0-indexed), char 19
        def_loc = self.server.on_definition(
            {"textDocument": {"uri": uri}, "position": {"line": 6, "character": 19}}
        )
        self.assertIsNotNone(def_loc)
        self.assertEqual(def_loc["uri"], uri)
        self.assertEqual(def_loc["range"]["start"]["line"], 1)  # `fn scale` is on line 1 (0-indexed)

        # Find references to `base_val` (declared on line 4, used on lines 5 and 6)
        refs_all = self.server.on_references(
            {
                "textDocument": {"uri": uri},
                "position": {"line": 5, "character": 24},
                "context": {"includeDeclaration": True},
            }
        )
        self.assertEqual(len(refs_all), 3)
        ref_lines = [r["range"]["start"]["line"] for r in refs_all]
        self.assertEqual(ref_lines, [4, 5, 6])

        # Find references excluding declaration
        refs_no_decl = self.server.on_references(
            {
                "textDocument": {"uri": uri},
                "position": {"line": 5, "character": 24},
                "context": {"includeDeclaration": False},
            }
        )
        self.assertEqual(len(refs_no_decl), 2)

    def test_document_symbols_rename_and_workspace_symbols(self) -> None:
        uri = "file:///workspace/symbols.obs"
        source = (
            "module SymMod\n"
            "type Config:\n"
            "    epochs: Int\n"
            "\n"
            "fn run_job(cfg: Config) -> Int:\n"
            "    let step: Int = cfg.epochs\n"
            "    return step\n"
            "\n"
            "let default_cfg: Config = Config(10)\n"
            "print(run_job(default_cfg))\n"
        )
        self.server.on_did_open({"textDocument": {"uri": uri, "version": 1, "text": source}})

        # Document symbols
        doc_syms = self.server.on_document_symbol({"textDocument": {"uri": uri}})
        sym_names = [s["name"] for s in doc_syms]
        self.assertEqual(sym_names, ["SymMod", "Config", "run_job", "default_cfg"])

        # Workspace symbol search
        ws_syms = self.server.on_workspace_symbol({"query": "run_"})
        self.assertEqual(len(ws_syms), 1)
        self.assertEqual(ws_syms[0]["name"], "run_job")

        # Rename `run_job` -> `execute_job`
        rename_edit = self.server.on_rename(
            {
                "textDocument": {"uri": uri},
                "position": {"line": 4, "character": 5},
                "newName": "execute_job",
            }
        )
        edits = rename_edit["changes"][uri]
        self.assertEqual(len(edits), 2)
        edited_lines = [e["range"]["start"]["line"] for e in edits]
        self.assertEqual(edited_lines, [4, 9])

    def test_stdio_jsonrpc_framing_over_subprocess(self) -> None:
        obs_root = Path(__file__).resolve().parent.parent
        init_req = json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
        ).encode("utf-8")
        shutdown_req = json.dumps(
            {"jsonrpc": "2.0", "id": 2, "method": "shutdown", "params": {}}
        ).encode("utf-8")
        exit_notif = json.dumps(
            {"jsonrpc": "2.0", "method": "exit", "params": {}}
        ).encode("utf-8")

        stream_bytes = (
            f"Content-Length: {len(init_req)}\r\n\r\n".encode("ascii")
            + init_req
            + f"Content-Length: {len(shutdown_req)}\r\n\r\n".encode("ascii")
            + shutdown_req
            + f"Content-Length: {len(exit_notif)}\r\n\r\n".encode("ascii")
            + exit_notif
        )

        proc = subprocess.run(
            [sys.executable, "-c", "import sys; from lsp.server import run_stdio_server; sys.exit(run_stdio_server())"],
            input=stream_bytes,
            capture_output=True,
            cwd=str(obs_root),
        )
        self.assertEqual(proc.returncode, 0)
        stdout_text = proc.stdout.decode("utf-8")
        self.assertIn('"name": "obstacle-lsp"', stdout_text)
        self.assertIn('"completionProvider"', stdout_text)


if __name__ == "__main__":
    unittest.main()
