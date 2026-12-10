"""
Phase 2 Verification Suite — VS Code Extension (nirexion.obstacle-language).
Validates extension manifest metadata, TextMate syntax highlighting grammars (.obs & .obir),
bracket matching and indentation rules, code snippets, and LSP/terminal command registration.
"""

from __future__ import annotations
import json
import re
import unittest
from pathlib import Path


class TestVSCodeExtension(unittest.TestCase):
    def setUp(self) -> None:
        self.ext_dir = Path(__file__).resolve().parent.parent / "editors" / "vscode"

    def test_extension_manifest_identity_and_contributions(self) -> None:
        pkg_path = self.ext_dir / "package.json"
        self.assertTrue(pkg_path.is_file())
        pkg = json.loads(pkg_path.read_text(encoding="utf-8"))

        self.assertEqual(pkg["displayName"], "OBSTACLE Language Support")
        self.assertEqual(f"{pkg['publisher']}.{pkg['name']}", "nirexion.obstacle-language")

        contributes = pkg["contributes"]
        lang_ids = {l["id"] for l in contributes["languages"]}
        self.assertIn("obstacle", lang_ids)
        self.assertIn("obir", lang_ids)

        obs_lang = next(l for l in contributes["languages"] if l["id"] == "obstacle")
        self.assertIn(".obs", obs_lang["extensions"])

        commands = {c["command"] for c in contributes["commands"]}
        self.assertIn("obstacle.runCurrentFile", commands)
        self.assertIn("obstacle.buildCurrentFile", commands)
        self.assertIn("obstacle.checkCurrentFile", commands)
        self.assertIn("obstacle.formatCurrentFile", commands)
        self.assertIn("obstacle.debugCurrentFile", commands)
        self.assertIn("obstacle.restartLanguageServer", commands)

    def test_textmate_grammar_patterns_compile_and_match_obs_syntax(self) -> None:
        grammar_path = self.ext_dir / "syntaxes" / "obstacle.tmLanguage.json"
        self.assertTrue(grammar_path.is_file())
        grammar = json.loads(grammar_path.read_text(encoding="utf-8"))

        self.assertEqual(grammar["scopeName"], "source.obstacle")
        repo = grammar["repository"]

        # Verify comment regex matches `# comment`
        comment_pat = repo["comments"]["patterns"][0]["match"]
        self.assertIsNotNone(re.search(comment_pat, "# full line comment"))

        # Verify keyword regex matches control flow and mutability keywords
        flow_pat = repo["keywords"]["patterns"][0]["match"]
        for kw in ("if", "elif", "else", "for", "in", "while", "return"):
            self.assertIsNotNone(re.search(flow_pat, kw))

        mut_pat = repo["keywords"]["patterns"][1]["match"]
        self.assertIsNotNone(re.search(mut_pat, "let"))
        self.assertIsNotNone(re.search(mut_pat, "mut"))

        # Verify types regex matches OBSTACLE primitive and collection types
        prim_pat = repo["types"]["patterns"][0]["match"]
        for t in ("Int", "Float", "Float64", "Bool", "String", "Void"):
            self.assertIsNotNone(re.search(prim_pat, t))

        coll_pat = repo["types"]["patterns"][1]["match"]
        for t in ("List", "Tensor"):
            self.assertIsNotNone(re.search(coll_pat, t))

    def test_language_configuration_brackets_and_indentation(self) -> None:
        cfg_path = self.ext_dir / "language-configuration.json"
        self.assertTrue(cfg_path.is_file())
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

        self.assertEqual(cfg["comments"]["lineComment"], "#")
        self.assertEqual(cfg["brackets"], [["{", "}"], ["[", "]"], ["(", ")"]])

        inc_pattern = cfg["indentationRules"]["increaseIndentPattern"]
        self.assertIsNotNone(re.match(inc_pattern, "fn calculate(a: Int) -> Int:"))
        self.assertIsNotNone(re.match(inc_pattern, "    if score >= 100: # comment"))
        self.assertIsNotNone(re.match(inc_pattern, "for i in range(10):"))

    def test_snippets_and_extension_entrypoints_exist(self) -> None:
        snippets_path = self.ext_dir / "snippets" / "obstacle.code-snippets"
        self.assertTrue(snippets_path.is_file())
        snippets = json.loads(snippets_path.read_text(encoding="utf-8"))
        prefixes = {v["prefix"] for v in snippets.values()}
        self.assertTrue({"module", "import", "fn", "type", "let", "mut", "if", "for", "while", "tensor"}.issubset(prefixes))

        ts_entry = self.ext_dir / "src" / "extension.ts"
        js_entry = self.ext_dir / "out" / "extension.js"
        self.assertTrue(ts_entry.is_file())
        if not js_entry.is_file():
            import subprocess
            repo_root = self.ext_dir.parent.parent.parent
            tsc_candidates = [
                repo_root / "node_modules" / ".bin" / ("tsc.cmd" if __import__("os").name == "nt" else "tsc"),
                "tsc",
            ]
            for tsc_bin in tsc_candidates:
                if isinstance(tsc_bin, Path) and not tsc_bin.is_file():
                    continue
                res = subprocess.run(
                    [str(tsc_bin), "-p", str(self.ext_dir / "tsconfig.json")],
                    cwd=str(repo_root),
                    capture_output=True,
                    text=True,
                )
                if res.returncode == 0 and js_entry.is_file():
                    break
        self.assertTrue(js_entry.is_file())
        self.assertIn("obstacleLanguageServer", ts_entry.read_text(encoding="utf-8"))
        self.assertIn("obstacle.runCurrentFile", js_entry.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
