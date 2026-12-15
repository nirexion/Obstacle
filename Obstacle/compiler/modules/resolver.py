"""
OBSTACLE Multi-File Module System & Project Compiler.

Reuses the existing Lexer, Parser, SemanticAnalyzer, OBIRGenerator, and Interpreter
to support:
  - `import <module>`, `import std.<module>`, and `import "<path>.obs"` statements
  - Deterministic relative & search-path module resolution
  - Circular dependency detection (`A -> B -> A`) with source-mapped diagnostics
  - Missing module & duplicate symbol conflict diagnostics
  - Both unqualified (`add(1, 2)`) and module-qualified (`math_utils.add(1, 2)`) access
  - Topological AST linking into a unified, validated OBIRModule
"""

from __future__ import annotations
from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from compiler.diagnostics.errors import SemanticError
from compiler.ir.obir import OBIRGenerator, OBIRModule
from compiler.lexer.lexer import Lexer
from compiler.parser.ast_nodes import (
    ASTNode,
    AssignStmt,
    AttemptStmt,
    AwaitExpr,
    BinaryExpr,
    CallArg,
    CallExpr,
    CastExpr,
    EngineDecl,
    ExprStmt,
    FnDecl,
    ForStmt,
    IdentifierExpr,
    IfBranch,
    IfStmt,
    ImportDecl,
    IndexExpr,
    ListExpr,
    LoopStmt,
    MatchArm,
    MatchStmt,
    MemberExpr,
    ModuleDecl,
    OwnershipExpr,
    Program,
    RaiseStmt,
    RangeExpr,
    ReleaseStmt,
    ReturnStmt,
    SpawnExpr,
    TensorExpr,
    TryPropagateExpr,
    TypeDecl,
    UnaryExpr,
    VarDecl,
    WhileStmt,
)
from compiler.parser.parser import Parser
from compiler.pkg.manager import discover_package_search_paths
from compiler.semantic.analyzer import SemanticAnalyzer, Symbol


@dataclass
class CompiledModuleUnit:
    """Represents a single resolved and validated .obs module in a multi-file project."""

    module_name: str
    alias: str
    filepath: str
    filename: str
    source: str
    ast: Program
    exported_symbols: List[Symbol] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "module_name": self.module_name,
            "alias": self.alias,
            "filepath": self.filepath,
            "filename": self.filename,
            "dependencies": self.dependencies,
            "exported_symbols": [s.to_dict() for s in self.exported_symbols if s.kind != "builtin"],
        }


@dataclass
class ProjectCompilationResult:
    """Result of compiling and linking a multi-file OBSTACLE project."""

    entry_file: str
    modules: List[CompiledModuleUnit]
    linked_ast: Program
    symbols: List[Symbol]
    obir_module: OBIRModule

    def to_dict(self) -> dict:
        return {
            "entry_file": self.entry_file,
            "modules": [m.to_dict() for m in self.modules],
            "linked_ast": self.linked_ast.to_dict(),
            "symbols": [s.to_dict() for s in self.symbols],
            "obir": self.obir_module.to_dict(),
        }


class ModuleResolver:
    """
    Resolves `import` declarations across `.obs` files, detects circular imports,
    checks individual module semantics, and links multi-file projects in topological order.
    """

    def __init__(self, search_paths: Optional[List[str]] = None) -> None:
        self.search_paths: List[str] = []
        if search_paths:
            for p in search_paths:
                if p and os.path.isdir(p):
                    resolved = str(Path(p).resolve())
                    if resolved not in self.search_paths:
                        self.search_paths.append(resolved)

        stdlib_dir = Path(__file__).resolve().parent.parent.parent / "stdlib"
        if stdlib_dir.is_dir():
            stdlib_str = str(stdlib_dir)
            if stdlib_str not in self.search_paths:
                self.search_paths.append(stdlib_str)

        self._resolved_cache: Dict[str, CompiledModuleUnit] = {}
        self._visiting_stack: List[str] = []
        self._topological_order: List[CompiledModuleUnit] = []

    def find_module_file(
        self,
        module_spec: str,
        importing_dir: str,
        source_overrides: Optional[Dict[str, str]] = None,
    ) -> Optional[str]:
        """Resolves a module specifier (`math_utils`, `std.text`, `pkg.vec`, `"lib/math.obs"`) to an absolute file path."""
        candidates: List[Path] = []
        pkg_dirs = discover_package_search_paths(importing_dir) if importing_dir else []
        dirs_to_check = [importing_dir]
        for d in self.search_paths + pkg_dirs:
            if d and d not in dirs_to_check:
                dirs_to_check.append(d)

        clean_spec = module_spec.strip()
        if clean_spec.endswith(".obs"):
            rel_path = clean_spec
            for d in dirs_to_check:
                candidates.append((Path(d) / rel_path).resolve())
        else:
            specs = [clean_spec]
            if clean_spec.startswith("std."):
                specs.append(clean_spec[4:])
            for sp in specs:
                slash_rel = sp.replace(".", os.sep) + ".obs"
                flat_rel = sp + ".obs"
                pkg_index_rel = os.path.join(sp.replace(".", os.sep), "src", f"{sp.split('.')[-1]}.obs")
                pkg_lib_rel = os.path.join(sp.replace(".", os.sep), "src", "lib.obs")
                for d in dirs_to_check:
                    candidates.append((Path(d) / slash_rel).resolve())
                    if flat_rel != slash_rel:
                        candidates.append((Path(d) / flat_rel).resolve())
                    candidates.append((Path(d) / pkg_index_rel).resolve())
                    candidates.append((Path(d) / pkg_lib_rel).resolve())

        for cand in candidates:
            cand_str = str(cand)
            if source_overrides and cand_str in source_overrides:
                return cand_str
            if cand.is_file():
                return cand_str

        return None

    def compile_project(
        self,
        entry_filepath: str,
        entry_source: Optional[str] = None,
        source_overrides: Optional[Dict[str, str]] = None,
    ) -> ProjectCompilationResult:
        """
        Compiles an entry `.obs` file and all transitively imported `.obs` modules,
        returning the topologically linked Program AST, verified Symbol table, and OBIRModule.
        """
        abs_entry = str(Path(entry_filepath).resolve())
        entry_dir = os.path.dirname(abs_entry)
        if entry_dir and entry_dir not in self.search_paths:
            self.search_paths.insert(0, entry_dir)

        overrides = dict(source_overrides or {})
        if entry_source is not None:
            overrides[abs_entry] = entry_source

        self._resolved_cache.clear()
        self._visiting_stack.clear()
        self._topological_order.clear()

        entry_unit = self._load_and_resolve_unit(
            filepath=abs_entry,
            source_overrides=overrides,
            importing_node=None,
            importing_filename="",
            importing_source_line=None,
        )

        # Build linked AST in topological dependency order (dependencies first, entry module last)
        linked_statements: List[ASTNode] = []
        known_module_aliases: Set[str] = set()
        declared_top_level_origins: Dict[str, Tuple[str, ASTNode]] = {}

        for unit in self._topological_order:
            known_module_aliases.add(unit.alias)
            known_module_aliases.add(unit.module_name)
            for stmt in unit.ast.statements:
                if isinstance(stmt, ImportDecl) and stmt.alias:
                    known_module_aliases.add(stmt.alias)

        for unit in self._topological_order:
            is_entry = unit.filepath == entry_unit.filepath
            for stmt in unit.ast.statements:
                if isinstance(stmt, ImportDecl):
                    continue
                rewritten_stmt = self._rewrite_qualified_access(stmt, known_module_aliases)

                if isinstance(rewritten_stmt, (FnDecl, TypeDecl)):
                    decl_name = rewritten_stmt.name
                    if decl_name in declared_top_level_origins:
                        prev_file, _ = declared_top_level_origins[decl_name]
                        if prev_file != unit.filename:
                            raise SemanticError(
                                f"Symbol collision: '{decl_name}' in '{unit.filename}' conflicts with declaration imported from '{prev_file}'",
                                line=rewritten_stmt.line,
                                column=rewritten_stmt.column,
                                filename=unit.filename,
                            )
                    declared_top_level_origins[decl_name] = (unit.filename, rewritten_stmt)
                    linked_statements.append(rewritten_stmt)
                elif isinstance(rewritten_stmt, VarDecl):
                    decl_name = rewritten_stmt.name
                    if decl_name in declared_top_level_origins and not rewritten_stmt.is_change:
                        prev_file, _ = declared_top_level_origins[decl_name]
                        if prev_file != unit.filename:
                            raise SemanticError(
                                f"Symbol collision: global variable '{decl_name}' in '{unit.filename}' conflicts with declaration imported from '{prev_file}'",
                                line=rewritten_stmt.line,
                                column=rewritten_stmt.column,
                                filename=unit.filename,
                            )
                    if not rewritten_stmt.is_change or decl_name not in declared_top_level_origins:
                        declared_top_level_origins[decl_name] = (unit.filename, rewritten_stmt)
                    linked_statements.append(rewritten_stmt)
                elif is_entry:
                    linked_statements.append(rewritten_stmt)

        linked_program = Program(
            line=1,
            column=1,
            module_decl=entry_unit.ast.module_decl or ModuleDecl(line=1, column=1, name=entry_unit.module_name),
            statements=linked_statements,
        )

        analyzer = SemanticAnalyzer(source=entry_unit.source, filename=entry_unit.filename)
        symbols = analyzer.analyze(linked_program)
        obir_mod = OBIRGenerator().generate(linked_program)

        return ProjectCompilationResult(
            entry_file=abs_entry,
            modules=list(self._topological_order),
            linked_ast=linked_program,
            symbols=symbols,
            obir_module=obir_mod,
        )

    def resolve_program_imports(
        self,
        ast: Program,
        current_file: str,
        source_overrides: Optional[Dict[str, str]] = None,
    ) -> List[CompiledModuleUnit]:
        """Resolves all imports declared in `ast` and returns their `CompiledModuleUnit` objects."""
        abs_curr = str(Path(current_file).resolve())
        curr_dir = os.path.dirname(abs_curr)
        overrides = dict(source_overrides or {})

        self._resolved_cache.clear()
        self._visiting_stack = [abs_curr]
        self._topological_order.clear()

        for stmt in ast.statements:
            if isinstance(stmt, ImportDecl):
                target_path = self.find_module_file(stmt.module_path, curr_dir, overrides)
                if target_path is None:
                    raise SemanticError(
                        f"Cannot resolve imported module '{stmt.module_path}'",
                        line=stmt.line,
                        column=stmt.column,
                        filename=os.path.basename(abs_curr),
                    )
                self._load_and_resolve_unit(
                    filepath=target_path,
                    source_overrides=overrides,
                    importing_node=stmt,
                    importing_filename=os.path.basename(abs_curr),
                    importing_source_line=None,
                )

        return list(self._topological_order)

    def _load_and_resolve_unit(
        self,
        filepath: str,
        source_overrides: Dict[str, str],
        importing_node: Optional[ImportDecl],
        importing_filename: str,
        importing_source_line: Optional[str],
    ) -> CompiledModuleUnit:
        abs_path = str(Path(filepath).resolve())
        filename = os.path.basename(abs_path)

        if abs_path in self._visiting_stack:
            cycle_start = self._visiting_stack.index(abs_path)
            cycle_files = [os.path.basename(p) for p in self._visiting_stack[cycle_start:]] + [filename]
            cycle_chain = " -> ".join(cycle_files)
            err_line = importing_node.line if importing_node else 1
            err_col = importing_node.column if importing_node else 1
            err_file = importing_filename or filename
            raise SemanticError(
                f"Circular import dependency detected: {cycle_chain}",
                line=err_line,
                column=err_col,
                source_line=importing_source_line,
                filename=err_file,
            )

        if abs_path in self._resolved_cache:
            return self._resolved_cache[abs_path]

        if abs_path in source_overrides:
            source = source_overrides[abs_path]
        elif os.path.isfile(abs_path):
            source = Path(abs_path).read_text(encoding="utf-8")
        else:
            err_line = importing_node.line if importing_node else 1
            err_col = importing_node.column if importing_node else 1
            raise SemanticError(
                f"Module file not found: '{filepath}'",
                line=err_line,
                column=err_col,
                filename=importing_filename or filename,
            )

        self._visiting_stack.append(abs_path)
        source_lines = source.replace("\r\n", "\n").split("\n")

        tokens = Lexer(source, filename=filename).tokenize()
        ast = Parser(tokens, source=source, filename=filename).parse()

        curr_dir = os.path.dirname(abs_path)
        dep_units: List[CompiledModuleUnit] = []
        dep_names: List[str] = []
        dep_aliases: Set[str] = set()

        for stmt in ast.statements:
            if isinstance(stmt, ImportDecl):
                s_line = source_lines[stmt.line - 1] if 1 <= stmt.line <= len(source_lines) else None
                target_path = self.find_module_file(stmt.module_path, curr_dir, source_overrides)
                if target_path is None:
                    self._visiting_stack.pop()
                    raise SemanticError(
                        f"Cannot resolve imported module '{stmt.module_path}' (searched in '{curr_dir}')",
                        line=stmt.line,
                        column=stmt.column,
                        source_line=s_line,
                        filename=filename,
                    )
                dep_unit = self._load_and_resolve_unit(
                    filepath=target_path,
                    source_overrides=source_overrides,
                    importing_node=stmt,
                    importing_filename=filename,
                    importing_source_line=s_line,
                )
                dep_units.append(dep_unit)
                dep_names.append(dep_unit.module_name)
                if stmt.alias:
                    dep_aliases.add(stmt.alias)

        analyzer = SemanticAnalyzer(source=source, filename=filename)
        for du in dep_units:
            dep_aliases.add(du.alias)
            dep_aliases.add(du.module_name)
            for sym in du.exported_symbols:
                if not analyzer.global_scope.resolve_local(sym.name):
                    analyzer.global_scope.define(sym)

        rewritten_stmts = [
            self._rewrite_qualified_access(s, dep_aliases)
            for s in ast.statements
            if not isinstance(s, ImportDecl)
        ]
        check_prog = Program(
            line=ast.line,
            column=ast.column,
            module_decl=ast.module_decl,
            statements=rewritten_stmts,
        )
        local_symbols = analyzer.analyze(check_prog)
        exported = [
            s
            for s in local_symbols
            if s.scope_name == "global" and s.kind in ("function", "type", "variable", "world", "agent", "npc")
        ]

        for du in dep_units:
            for sym in du.exported_symbols:
                if all(e.name != sym.name for e in exported):
                    exported.append(sym)

        stem = Path(abs_path).stem
        mod_name = ast.module_decl.name if ast.module_decl else stem

        unit = CompiledModuleUnit(
            module_name=mod_name,
            alias=stem,
            filepath=abs_path,
            filename=filename,
            source=source,
            ast=ast,
            exported_symbols=exported,
            dependencies=dep_names,
        )

        self._visiting_stack.pop()
        self._resolved_cache[abs_path] = unit
        self._topological_order.append(unit)
        return unit

    @classmethod
    def _rewrite_qualified_access(cls, node: ASTNode, module_aliases: Set[str]) -> ASTNode:
        """
        Rewrites module-qualified references like `math_utils.square(5)` or `MathUtils.PI`
        to `square(5)` and `PI` when the receiver is a known imported module name/alias.
        """
        if not module_aliases:
            return node

        if isinstance(node, FnDecl):
            return FnDecl(
                line=node.line,
                column=node.column,
                name=node.name,
                params=node.params,
                return_type=node.return_type,
                body=[cls._rewrite_qualified_access(s, module_aliases) for s in node.body],
                return_type_explicit=node.return_type_explicit,
                generic_params=list(node.generic_params),
                is_async=node.is_async,
            )
        if isinstance(node, VarDecl):
            return VarDecl(
                line=node.line,
                column=node.column,
                name=node.name,
                mutable=node.mutable,
                type_annotation=node.type_annotation,
                initializer=cls._rewrite_qualified_access(node.initializer, module_aliases),
                is_const=node.is_const,
                is_change=node.is_change,
                is_reassignment=node.is_reassignment,
            )
        if isinstance(node, AssignStmt):
            return AssignStmt(
                line=node.line,
                column=node.column,
                target=cls._rewrite_qualified_access(node.target, module_aliases),
                operator=node.operator,
                value=cls._rewrite_qualified_access(node.value, module_aliases),
            )
        if isinstance(node, IfStmt):
            new_branches = [
                IfBranch(
                    condition=cls._rewrite_qualified_access(b.condition, module_aliases),
                    body=[cls._rewrite_qualified_access(s, module_aliases) for s in b.body],
                    line=b.line,
                    column=b.column,
                )
                for b in node.branches
            ]
            new_else = (
                [cls._rewrite_qualified_access(s, module_aliases) for s in node.else_body]
                if node.else_body
                else None
            )
            return IfStmt(line=node.line, column=node.column, branches=new_branches, else_body=new_else)
        if isinstance(node, ForStmt):
            return ForStmt(
                line=node.line,
                column=node.column,
                iterator_name=node.iterator_name,
                iterable=cls._rewrite_qualified_access(node.iterable, module_aliases),
                body=[cls._rewrite_qualified_access(s, module_aliases) for s in node.body],
            )
        if isinstance(node, WhileStmt):
            return WhileStmt(
                line=node.line,
                column=node.column,
                condition=cls._rewrite_qualified_access(node.condition, module_aliases),
                body=[cls._rewrite_qualified_access(s, module_aliases) for s in node.body],
            )
        if isinstance(node, LoopStmt):
            return LoopStmt(
                line=node.line,
                column=node.column,
                count_expr=cls._rewrite_qualified_access(node.count_expr, module_aliases) if node.count_expr else None,
                body=[cls._rewrite_qualified_access(s, module_aliases) for s in node.body],
            )
        if isinstance(node, MatchStmt):
            return MatchStmt(
                line=node.line,
                column=node.column,
                subject=cls._rewrite_qualified_access(node.subject, module_aliases),
                arms=[
                    MatchArm(
                        pattern=cls._rewrite_qualified_access(a.pattern, module_aliases) if a.pattern else None,
                        body=[cls._rewrite_qualified_access(s, module_aliases) for s in a.body],
                        line=a.line,
                        column=a.column,
                    )
                    for a in node.arms
                ],
            )
        if isinstance(node, AttemptStmt):
            return AttemptStmt(
                line=node.line,
                column=node.column,
                try_body=[cls._rewrite_qualified_access(s, module_aliases) for s in node.try_body],
                rescue_var=node.rescue_var,
                rescue_body=(
                    [cls._rewrite_qualified_access(s, module_aliases) for s in node.rescue_body]
                    if node.rescue_body is not None
                    else None
                ),
                ensure_body=(
                    [cls._rewrite_qualified_access(s, module_aliases) for s in node.ensure_body]
                    if node.ensure_body is not None
                    else None
                ),
            )
        if isinstance(node, RaiseStmt):
            return RaiseStmt(
                line=node.line,
                column=node.column,
                message_expr=cls._rewrite_qualified_access(node.message_expr, module_aliases),
            )
        if isinstance(node, ReturnStmt):
            return ReturnStmt(
                line=node.line,
                column=node.column,
                value=cls._rewrite_qualified_access(node.value, module_aliases) if node.value else None,
            )
        if isinstance(node, ReleaseStmt):
            return ReleaseStmt(
                line=node.line,
                column=node.column,
                target=cls._rewrite_qualified_access(node.target, module_aliases),
            )
        if isinstance(node, ExprStmt):
            return ExprStmt(
                line=node.line,
                column=node.column,
                expression=cls._rewrite_qualified_access(node.expression, module_aliases),
            )
        if isinstance(node, BinaryExpr):
            return BinaryExpr(
                line=node.line,
                column=node.column,
                left=cls._rewrite_qualified_access(node.left, module_aliases),
                operator=node.operator,
                right=cls._rewrite_qualified_access(node.right, module_aliases),
            )
        if isinstance(node, UnaryExpr):
            return UnaryExpr(
                line=node.line,
                column=node.column,
                operator=node.operator,
                operand=cls._rewrite_qualified_access(node.operand, module_aliases),
            )
        if isinstance(node, RangeExpr):
            return RangeExpr(
                line=node.line,
                column=node.column,
                start=cls._rewrite_qualified_access(node.start, module_aliases),
                end=cls._rewrite_qualified_access(node.end, module_aliases),
                inclusive=node.inclusive,
            )
        if isinstance(node, CastExpr):
            return CastExpr(
                line=node.line,
                column=node.column,
                expr=cls._rewrite_qualified_access(node.expr, module_aliases),
                target_type=node.target_type,
            )
        if isinstance(node, TryPropagateExpr):
            return TryPropagateExpr(
                line=node.line,
                column=node.column,
                expr=cls._rewrite_qualified_access(node.expr, module_aliases),
            )
        if isinstance(node, OwnershipExpr):
            return OwnershipExpr(
                line=node.line,
                column=node.column,
                op=node.op,
                operand=cls._rewrite_qualified_access(node.operand, module_aliases),
            )
        if isinstance(node, SpawnExpr):
            return SpawnExpr(
                line=node.line,
                column=node.column,
                expr=cls._rewrite_qualified_access(node.expr, module_aliases),
            )
        if isinstance(node, AwaitExpr):
            return AwaitExpr(
                line=node.line,
                column=node.column,
                expr=cls._rewrite_qualified_access(node.expr, module_aliases),
            )
        if isinstance(node, CallExpr):
            new_callee = cls._rewrite_qualified_access(node.callee, module_aliases)
            new_args = [
                CallArg(
                    value=cls._rewrite_qualified_access(a.value, module_aliases),
                    name=a.name,
                )
                for a in node.args
            ]
            return CallExpr(line=node.line, column=node.column, callee=new_callee, args=new_args)
        if isinstance(node, MemberExpr):
            if isinstance(node.object_expr, IdentifierExpr) and node.object_expr.name in module_aliases:
                return IdentifierExpr(
                    line=node.line,
                    column=node.column,
                    name=node.property_name,
                )
            return MemberExpr(
                line=node.line,
                column=node.column,
                object_expr=cls._rewrite_qualified_access(node.object_expr, module_aliases),
                property_name=node.property_name,
            )
        if isinstance(node, IndexExpr):
            return IndexExpr(
                line=node.line,
                column=node.column,
                object_expr=cls._rewrite_qualified_access(node.object_expr, module_aliases),
                index_expr=cls._rewrite_qualified_access(node.index_expr, module_aliases),
            )
        if isinstance(node, ListExpr):
            return ListExpr(
                line=node.line,
                column=node.column,
                elements=[cls._rewrite_qualified_access(e, module_aliases) for e in node.elements],
            )
        if isinstance(node, TensorExpr):
            return TensorExpr(
                line=node.line,
                column=node.column,
                data_expr=cls._rewrite_qualified_access(node.data_expr, module_aliases),
            )

        return node
