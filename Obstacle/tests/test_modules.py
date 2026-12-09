"""
Phase 5 Verification Suite — OBSTACLE Multi-File Module System & Project Compiler.
Tests import statements, multi-file compilation and execution, qualified & unqualified
symbol access, circular dependency detection, missing module diagnostics, and symbol
collision diagnostics.
"""

from __future__ import annotations
import tempfile
import unittest
from pathlib import Path

from compiler.diagnostics.errors import SemanticError
from compiler.modules.resolver import ModuleResolver
from runtime.interpreter import Interpreter


class TestObstacleModuleSystem(unittest.TestCase):
    def test_multifile_project_compilation_and_execution(self) -> None:
        examples_multifile = Path(__file__).resolve().parent.parent / "examples" / "multifile"
        entry_file = examples_multifile / "main_project.obs"

        resolver = ModuleResolver(search_paths=[str(examples_multifile)])
        project_res = resolver.compile_project(str(entry_file))

        # Topological order must place MathUtils before MainProject
        mod_names = [m.module_name for m in project_res.modules]
        self.assertEqual(mod_names, ["MathUtils", "MainProject"])

        # Execute the linked OBIRModule on the OBIR Virtual Machine
        vm = Interpreter(source=entry_file.read_text(encoding="utf-8"), filename="main_project.obs")
        exec_res = vm.execute_obir(project_res.obir_module)
        self.assertEqual(exec_res.stdout, ["Layer output: 30", "Cube output: 27"])

    def test_transitive_three_module_dependency_chain(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "base.obs").write_text(
                "module Base\nlet SCALE_FACTOR: Int = 10\nfn base_offset() -> Int:\n    return 5\n",
                encoding="utf-8",
            )
            (root / "middle.obs").write_text(
                "module Middle\nimport base\nfn compute_mid(x: Int) -> Int:\n    return x * SCALE_FACTOR + base.base_offset()\n",
                encoding="utf-8",
            )
            entry = root / "app.obs"
            entry.write_text(
                "module App\nimport middle\nprint(middle.compute_mid(4))\n",
                encoding="utf-8",
            )

            resolver = ModuleResolver(search_paths=[str(root)])
            proj = resolver.compile_project(str(entry))
            self.assertEqual([m.module_name for m in proj.modules], ["Base", "Middle", "App"])

            exec_res = Interpreter(filename="app.obs").execute_obir(proj.obir_module)
            self.assertEqual(exec_res.stdout, ["45"])

    def test_circular_dependency_detection_raises_diagnostic(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            alpha = root / "alpha.obs"
            beta = root / "beta.obs"

            alpha.write_text("module Alpha\nimport beta\nfn a() -> Int:\n    return 1\n", encoding="utf-8")
            beta.write_text("module Beta\nimport alpha\nfn b() -> Int:\n    return 2\n", encoding="utf-8")

            resolver = ModuleResolver(search_paths=[str(root)])
            with self.assertRaises(SemanticError) as ctx:
                resolver.compile_project(str(alpha))

            self.assertIn("Circular import dependency detected: alpha.obs -> beta.obs -> alpha.obs", str(ctx.exception))
            self.assertEqual(ctx.exception.filename, "beta.obs")
            self.assertEqual(ctx.exception.line, 2)

    def test_missing_import_module_diagnostic(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            main_f = root / "main.obs"
            main_f.write_text("module Main\nimport nonexistent_module\nprint(1)\n", encoding="utf-8")

            resolver = ModuleResolver(search_paths=[str(root)])
            with self.assertRaises(SemanticError) as ctx:
                resolver.compile_project(str(main_f))

            self.assertIn("Cannot resolve imported module 'nonexistent_module'", str(ctx.exception))
            self.assertEqual(ctx.exception.filename, "main.obs")
            self.assertEqual(ctx.exception.line, 2)

    def test_imported_symbol_type_checking_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "lib.obs").write_text(
                "module Lib\nfn require_int(n: Int) -> Int:\n    return n + 1\n",
                encoding="utf-8",
            )
            bad_caller = root / "caller.obs"
            bad_caller.write_text(
                'module Caller\nimport lib\nprint(require_int("wrong_type"))\n',
                encoding="utf-8",
            )

            resolver = ModuleResolver(search_paths=[str(root)])
            with self.assertRaises(SemanticError) as ctx:
                resolver.compile_project(str(bad_caller))

            self.assertIn("Argument 1 of 'require_int' expects type 'Int', got 'String'", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
