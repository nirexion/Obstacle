"""
Static code quality linter for the OBSTACLE programming language (`obs lint`).

Checks real AST patterns with zero false-positive placeholders:
  - W101: Unused local variable (ignoring `_`-prefixed intentional discards)
  - W102: Mutable variable (`change` / `mut`) that is never modified (suggests `store`)
  - W103: Unreachable statement after `return`, `break`, `continue`, or `raise`
  - W104: Inner local variable shadowing an enclosing local variable in the same function
  - W105: Redundant self-comparison (e.g. `x == x`, `x != x`, `x < x`, `x > x`)
  - W106: Constant boolean branch condition (`when true:` / `if false:`)
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Optional

from compiler.lexer.lexer import Lexer
from compiler.parser.ast_nodes import (
    ASTNode,
    AssignStmt,
    AttemptStmt,
    AwaitExpr,
    BinaryExpr,
    BreakStmt,
    CallExpr,
    CastExpr,
    ContinueStmt,
    ExprStmt,
    FnDecl,
    ForStmt,
    IdentifierExpr,
    IfStmt,
    IndexExpr,
    ListExpr,
    LiteralExpr,
    LoopStmt,
    MatchStmt,
    MemberExpr,
    OwnershipExpr,
    Program,
    RaiseStmt,
    RangeExpr,
    ReleaseStmt,
    ReturnStmt,
    SpawnExpr,
    TensorExpr,
    TryPropagateExpr,
    UnaryExpr,
    VarDecl,
    WhileStmt,
)
from compiler.parser.parser import Parser
from compiler.semantic.analyzer import SemanticAnalyzer


@dataclass
class LintWarning:
    code: str
    message: str
    line: int
    column: int
    filename: str = "<input>"
    severity: str = "warning"
    suggestion: Optional[str] = None
    source_line: Optional[str] = None

    def format_warning(self) -> str:
        header = f"[LintWarning] ({self.code}) {self.filename}:{self.line}:{self.column}: {self.message}"
        parts = [header]
        if self.source_line is not None:
            caret = " " * max(0, self.column - 1) + "^"
            parts.append(f"    {self.source_line}")
            parts.append(f"    {caret}")
        if self.suggestion:
            parts.append(f"Suggestion: {self.suggestion}")
        return "\n".join(parts)

    def to_dict(self) -> dict:
        data = {
            "stage": "Lint",
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "line": self.line,
            "column": self.column,
            "filename": self.filename,
            "formatted": self.format_warning(),
        }
        if self.suggestion:
            data["suggestion"] = self.suggestion
        return data


@dataclass
class _VarTrack:
    name: str
    mutable: bool
    line: int
    column: int
    read_count: int = 0
    write_count: int = 0
    is_local: bool = True


class _LintScope:
    def __init__(self, parent: Optional["_LintScope"] = None, is_function_root: bool = False) -> None:
        self.parent = parent
        self.is_function_root = is_function_root
        self.vars: Dict[str, _VarTrack] = {}

    def resolve(self, name: str) -> Optional[_VarTrack]:
        if name in self.vars:
            return self.vars[name]
        if self.parent is not None:
            return self.parent.resolve(name)
        return None

    def resolve_in_function(self, name: str) -> Optional[_VarTrack]:
        if name in self.vars:
            return self.vars[name]
        if self.parent is not None and not self.is_function_root:
            return self.parent.resolve_in_function(name)
        return None


class ObstacleLinter:
    def __init__(self, source: str = "", filename: str = "<input>") -> None:
        self.source_lines = source.replace("\r\n", "\n").split("\n") if source else []
        self.filename = filename
        self.warnings: List[LintWarning] = []

    def _source_line(self, line_num: int) -> Optional[str]:
        if 1 <= line_num <= len(self.source_lines):
            return self.source_lines[line_num - 1]
        return None

    def _warn(
        self,
        code: str,
        message: str,
        line: int,
        column: int,
        suggestion: Optional[str] = None,
    ) -> None:
        self.warnings.append(
            LintWarning(
                code=code,
                message=message,
                line=line,
                column=column,
                filename=self.filename,
                suggestion=suggestion,
                source_line=self._source_line(line),
            )
        )

    def lint(self, program: Program) -> List[LintWarning]:
        self.warnings = []
        root_scope = _LintScope(parent=None, is_function_root=False)
        self._lint_block(program.statements, root_scope, in_function=False)
        self._finalize_scope(root_scope, check_unused=False)
        self.warnings.sort(key=lambda w: (w.line, w.column, w.code))
        return self.warnings

    def _finalize_scope(self, scope: _LintScope, check_unused: bool) -> None:
        for track in scope.vars.values():
            if track.name.startswith("_"):
                continue
            if check_unused and track.is_local and track.read_count == 0 and track.write_count == 0:
                self._warn(
                    "W101",
                    f"Unused variable '{track.name}'",
                    track.line,
                    track.column,
                    suggestion=f"Remove '{track.name}' or prefix it with '_{track.name}' if intentionally unused.",
                )
            elif track.mutable and track.write_count == 0:
                self._warn(
                    "W102",
                    f"Mutable variable '{track.name}' is never reassigned or mutated",
                    track.line,
                    track.column,
                    suggestion=f"Declare '{track.name}' with 'store' (or 'let') so immutability is guaranteed.",
                )

    def _lint_block(self, stmts: List[ASTNode], scope: _LintScope, in_function: bool) -> None:
        terminated = False
        warned_unreachable = False
        for stmt in stmts:
            if terminated and not warned_unreachable:
                self._warn(
                    "W103",
                    "Unreachable code detected after control-flow exit",
                    stmt.line,
                    stmt.column,
                    suggestion="Remove unreachable statements after 'return', 'break', 'continue', or 'raise'.",
                )
                warned_unreachable = True

            self._lint_stmt(stmt, scope, in_function=in_function)
            if isinstance(stmt, (ReturnStmt, BreakStmt, ContinueStmt, RaiseStmt)):
                terminated = True

    def _mark_read(self, name: str, scope: _LintScope) -> None:
        track = scope.resolve(name)
        if track is not None:
            track.read_count += 1

    def _mark_write(self, name: str, scope: _LintScope) -> None:
        track = scope.resolve(name)
        if track is not None:
            track.write_count += 1

    def _lint_stmt(self, node: ASTNode, scope: _LintScope, in_function: bool) -> None:
        if isinstance(node, FnDecl):
            fn_scope = _LintScope(parent=scope, is_function_root=True)
            for p in node.params:
                if p.default_value is not None:
                    self._lint_expr(p.default_value, scope)
                fn_scope.vars[p.name] = _VarTrack(
                    name=p.name,
                    mutable=False,
                    line=p.line,
                    column=p.column,
                    is_local=False,  # Don't warn unused parameters by default (interfaces/callbacks)
                )
            self._lint_block(node.body, fn_scope, in_function=True)
            self._finalize_scope(fn_scope, check_unused=True)
            return

        if isinstance(node, VarDecl):
            self._lint_expr(node.initializer, scope)
            if node.is_reassignment:
                self._mark_write(node.name, scope)
                return

            if in_function and not node.name.startswith("_"):
                outer = scope.parent.resolve_in_function(node.name) if (scope.parent and not scope.is_function_root) else None
                if outer is not None:
                    self._warn(
                        "W104",
                        f"Variable '{node.name}' shadows outer variable declared on line {outer.line}",
                        node.line,
                        node.column,
                        suggestion=f"Rename '{node.name}' to avoid confusion, or update it with 'change {node.name} = ...'.",
                    )

            scope.vars[node.name] = _VarTrack(
                name=node.name,
                mutable=node.mutable,
                line=node.line,
                column=node.column,
                is_local=in_function,
            )
            return

        if isinstance(node, AssignStmt):
            self._lint_expr(node.value, scope)
            root = node.target
            while isinstance(root, (MemberExpr, IndexExpr)):
                if isinstance(root, IndexExpr):
                    self._lint_expr(root.index_expr, scope)
                root = root.object_expr
            if isinstance(root, IdentifierExpr):
                self._mark_write(root.name, scope)
                if node.operator != "=":
                    self._mark_read(root.name, scope)
            return

        if isinstance(node, IfStmt):
            for branch in node.branches:
                if isinstance(branch.condition, LiteralExpr) and branch.condition.literal_type == "Bool":
                    val_str = "true" if branch.condition.value else "false"
                    self._warn(
                        "W106",
                        f"Condition is always '{val_str}'",
                        branch.condition.line,
                        branch.condition.column,
                        suggestion="Simplify this conditional branch or replace the constant with a real condition.",
                    )
                self._lint_expr(branch.condition, scope)
                sub = _LintScope(parent=scope)
                self._lint_block(branch.body, sub, in_function=in_function)
                self._finalize_scope(sub, check_unused=in_function)
            if node.else_body is not None:
                sub = _LintScope(parent=scope)
                self._lint_block(node.else_body, sub, in_function=in_function)
                self._finalize_scope(sub, check_unused=in_function)
            return

        if isinstance(node, ForStmt):
            self._lint_expr(node.iterable, scope)
            sub = _LintScope(parent=scope)
            sub.vars[node.iterator_name] = _VarTrack(
                name=node.iterator_name,
                mutable=False,
                line=node.line,
                column=node.column,
                is_local=True,
            )
            self._lint_block(node.body, sub, in_function=in_function)
            self._finalize_scope(sub, check_unused=in_function)
            return

        if isinstance(node, WhileStmt):
            self._lint_expr(node.condition, scope)
            sub = _LintScope(parent=scope)
            self._lint_block(node.body, sub, in_function=in_function)
            self._finalize_scope(sub, check_unused=in_function)
            return

        if isinstance(node, LoopStmt):
            if node.count_expr is not None:
                self._lint_expr(node.count_expr, scope)
            sub = _LintScope(parent=scope)
            self._lint_block(node.body, sub, in_function=in_function)
            self._finalize_scope(sub, check_unused=in_function)
            return

        if isinstance(node, MatchStmt):
            self._lint_expr(node.subject, scope)
            for arm in node.arms:
                if arm.pattern is not None:
                    self._lint_expr(arm.pattern, scope)
                sub = _LintScope(parent=scope)
                self._lint_block(arm.body, sub, in_function=in_function)
                self._finalize_scope(sub, check_unused=in_function)
            return

        if isinstance(node, AttemptStmt):
            sub_try = _LintScope(parent=scope)
            self._lint_block(node.try_body, sub_try, in_function=in_function)
            self._finalize_scope(sub_try, check_unused=in_function)
            if node.rescue_body is not None:
                sub_r = _LintScope(parent=scope)
                if node.rescue_var:
                    sub_r.vars[node.rescue_var] = _VarTrack(
                        name=node.rescue_var,
                        mutable=False,
                        line=node.line,
                        column=node.column,
                        is_local=False,
                    )
                self._lint_block(node.rescue_body, sub_r, in_function=in_function)
                self._finalize_scope(sub_r, check_unused=in_function)
            if node.ensure_body is not None:
                sub_e = _LintScope(parent=scope)
                self._lint_block(node.ensure_body, sub_e, in_function=in_function)
                self._finalize_scope(sub_e, check_unused=in_function)
            return

        if isinstance(node, RaiseStmt):
            self._lint_expr(node.message_expr, scope)
            return

        if isinstance(node, ReturnStmt):
            if node.value is not None:
                self._lint_expr(node.value, scope)
            return

        if isinstance(node, ReleaseStmt):
            self._lint_expr(node.target, scope)
            return

        if isinstance(node, ExprStmt):
            self._lint_expr(node.expression, scope)
            return

    def _lint_expr(self, expr: ASTNode, scope: _LintScope) -> None:
        if isinstance(expr, IdentifierExpr):
            self._mark_read(expr.name, scope)
            return

        if isinstance(expr, BinaryExpr):
            self._lint_expr(expr.left, scope)
            self._lint_expr(expr.right, scope)
            if (
                expr.operator in ("==", "!=", "<", "<=", ">", ">=")
                and isinstance(expr.left, IdentifierExpr)
                and isinstance(expr.right, IdentifierExpr)
                and expr.left.name == expr.right.name
            ):
                self._warn(
                    "W105",
                    f"Redundant self-comparison '{expr.left.name} {expr.operator} {expr.right.name}'",
                    expr.line,
                    expr.column,
                    suggestion="Check if you meant to compare two different variables.",
                )
            return

        if isinstance(expr, UnaryExpr):
            self._lint_expr(expr.operand, scope)
            return

        if isinstance(expr, RangeExpr):
            self._lint_expr(expr.start, scope)
            self._lint_expr(expr.end, scope)
            return

        if isinstance(expr, CastExpr):
            self._lint_expr(expr.expr, scope)
            return

        if isinstance(expr, TryPropagateExpr):
            self._lint_expr(expr.expr, scope)
            return

        if isinstance(expr, OwnershipExpr):
            self._lint_expr(expr.operand, scope)
            return

        if isinstance(expr, (SpawnExpr, AwaitExpr)):
            self._lint_expr(expr.expr, scope)
            return

        if isinstance(expr, CallExpr):
            self._lint_expr(expr.callee, scope)
            # Calls like list_push(arr, x), list_pop(arr), map_set(m, k, v), map_remove(m, k) mutate arg 0!
            mutating_builtins = {
                "list_push",
                "list_pop",
                "map_set",
                "map_remove",
                "ecs_add_component",
                "ecs_set_velocity",
            }
            if isinstance(expr.callee, IdentifierExpr) and expr.callee.name in mutating_builtins and expr.args:
                first_arg = expr.args[0].value
                if isinstance(first_arg, IdentifierExpr):
                    self._mark_write(first_arg.name, scope)
            for arg in expr.args:
                self._lint_expr(arg.value, scope)
            return

        if isinstance(expr, MemberExpr):
            self._lint_expr(expr.object_expr, scope)
            return

        if isinstance(expr, IndexExpr):
            self._lint_expr(expr.object_expr, scope)
            self._lint_expr(expr.index_expr, scope)
            return

        if isinstance(expr, ListExpr):
            for e in expr.elements:
                self._lint_expr(e, scope)
            return

        if isinstance(expr, TensorExpr):
            self._lint_expr(expr.data_expr, scope)
            return


def lint_source(source: str, filename: str = "<input>") -> List[LintWarning]:
    """Lexes, parses, runs semantic analysis (for `change` resolution), and lints OBSTACLE source."""
    tokens = Lexer(source, filename=filename).tokenize()
    program = Parser(tokens, source=source, filename=filename).parse()
    # Run semantic analyzer when standalone (no imports) so `change` reassignments are tagged accurately
    try:
        SemanticAnalyzer(source=source, filename=filename).analyze(program)
    except Exception:
        pass
    return ObstacleLinter(source=source, filename=filename).lint(program)
