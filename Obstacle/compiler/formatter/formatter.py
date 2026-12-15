"""
AST-backed canonical source code formatter for the OBSTACLE language (`obs fmt`).

Features:
  - Reuses the existing OBSTACLE Lexer and Parser (v0.1 + Generation 2 v1.0 syntax).
  - Enforces 4-space indentation, canonical operator spacing, and blank-line grouping.
  - Preserves standalone and inline `#` comments.
  - Preserves operator precedence via precedence-aware parenthesization.
  - Verifies semantic invariance (formatted code lowers to identical OBIR instructions).
"""

from __future__ import annotations
import json
from typing import Dict, List, Optional, Tuple

from compiler.ir.obir import OBIRGenerator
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
    EngineDecl,
    ExprStmt,
    FnDecl,
    ForStmt,
    IdentifierExpr,
    IfStmt,
    ImportDecl,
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
    TypeDecl,
    UnaryExpr,
    VarDecl,
    WhileStmt,
)
from compiler.parser.parser import Parser

INDENT_UNIT = "    "

OPERATOR_PRECEDENCE: Dict[str, int] = {
    "or": 1,
    "and": 2,
    "==": 3,
    "!=": 3,
    "<": 4,
    "<=": 4,
    ">": 4,
    ">=": 4,
    "..": 4,
    "..=": 4,
    "+": 5,
    "-": 5,
    "*": 6,
    "/": 6,
    "%": 6,
    "@": 6,
    "as": 6,
    "**": 7,
}


def _strip_line_Nums(ir_insts: list) -> list:
    """Normalizes OBIR instructions ignoring line/column coordinates to verify semantic invariance."""
    return [
        (i.opcode, i.dest, tuple(i.operands), i.type_tag)
        for i in ir_insts
    ]


class ObstacleFormatter:
    """Formats OBSTACLE (.obs) source code into a canonical, idempotent layout."""

    def __init__(self, indent_size: int = 4) -> None:
        self.indent_unit = " " * indent_size

    def format(self, source: str, filename: str = "<input>", verify_semantics: bool = True) -> str:
        tokens = Lexer(source, filename=filename).tokenize()
        program = Parser(tokens, source=source, filename=filename).parse()

        standalone_comments, inline_comments = self._extract_comments(source)
        emitted_comment_lines: set[int] = set()

        out_lines: List[str] = []

        def emit_preceding_comments(target_line: int, indent_level: int) -> None:
            prefix = self.indent_unit * indent_level
            for c_line in sorted(standalone_comments.keys()):
                if c_line < target_line and c_line not in emitted_comment_lines:
                    emitted_comment_lines.add(c_line)
                    out_lines.append(f"{prefix}{standalone_comments[c_line]}")

        def attach_inline(line_text: str, source_line: int) -> str:
            if source_line in inline_comments and source_line not in emitted_comment_lines:
                emitted_comment_lines.add(source_line)
                return f"{line_text}  {inline_comments[source_line]}"
            return line_text

        if program.module_decl:
            m = program.module_decl
            emit_preceding_comments(m.line, 0)
            out_lines.append(attach_inline(f"module {m.name}", m.line))
            if program.statements:
                out_lines.append("")

        stmts = program.statements
        for idx, stmt in enumerate(stmts):
            emit_preceding_comments(stmt.line, 0)
            if idx > 0:
                prev = stmts[idx - 1]
                if isinstance(stmt, (FnDecl, TypeDecl)) or isinstance(prev, (FnDecl, TypeDecl)):
                    if out_lines and out_lines[-1] != "":
                        out_lines.append("")
                elif isinstance(prev, ImportDecl) and not isinstance(stmt, ImportDecl):
                    if out_lines and out_lines[-1] != "":
                        out_lines.append("")

            self._format_stmt(
                stmt,
                indent_level=0,
                out_lines=out_lines,
                emit_preceding_comments=emit_preceding_comments,
                attach_inline=attach_inline,
            )

        for c_line in sorted(standalone_comments.keys()):
            if c_line not in emitted_comment_lines:
                emitted_comment_lines.add(c_line)
                out_lines.append(standalone_comments[c_line])

        normalized_lines: List[str] = []
        for line in out_lines:
            stripped = line.rstrip()
            if stripped == "":
                if normalized_lines and normalized_lines[-1] != "":
                    normalized_lines.append("")
            else:
                normalized_lines.append(stripped)

        while normalized_lines and normalized_lines[-1] == "":
            normalized_lines.pop()

        formatted = "\n".join(normalized_lines) + "\n" if normalized_lines else "\n"

        if verify_semantics:
            self._verify_semantic_equivalence(program, formatted, filename)

        return formatted

    def _format_stmt(
        self,
        node: ASTNode,
        indent_level: int,
        out_lines: List[str],
        emit_preceding_comments: callable,
        attach_inline: callable,
    ) -> None:
        prefix = self.indent_unit * indent_level
        emit_preceding_comments(node.line, indent_level)

        if isinstance(node, ImportDecl):
            default_alias = node.module_path.split(".")[-1].replace(".obs", "")
            alias_part = f" as {node.alias}" if node.alias and node.alias != default_alias else ""
            if node.module_path.endswith(".obs") or "/" in node.module_path:
                line = f'{prefix}import "{node.module_path}"{alias_part}'
            else:
                line = f"{prefix}import {node.module_path}{alias_part}"
            out_lines.append(attach_inline(line, node.line))
            return

        if isinstance(node, TypeDecl):
            gen_part = f"<{', '.join(node.generic_params)}>" if node.generic_params else ""
            out_lines.append(attach_inline(f"{prefix}type {node.name}{gen_part}:", node.line))
            field_prefix = self.indent_unit * (indent_level + 1)
            for f in node.fields:
                emit_preceding_comments(f.line, indent_level + 1)
                out_lines.append(attach_inline(f"{field_prefix}{f.name}: {f.type_annotation}", f.line))
            return

        if isinstance(node, EngineDecl):
            prop_prefix = self.indent_unit * (indent_level + 1)
            if node.use_braces:
                out_lines.append(attach_inline(f"{prefix}{node.decl_kind} {node.name} {{", node.line))
                for p in node.properties:
                    emit_preceding_comments(p.line, indent_level + 1)
                    val_str = self._format_expr(p.value)
                    out_lines.append(attach_inline(f"{prop_prefix}{p.name}: {val_str}", p.line))
                out_lines.append(f"{prefix}}}")
            else:
                out_lines.append(attach_inline(f"{prefix}{node.decl_kind} {node.name}:", node.line))
                for p in node.properties:
                    emit_preceding_comments(p.line, indent_level + 1)
                    val_str = self._format_expr(p.value)
                    out_lines.append(attach_inline(f"{prop_prefix}{p.name}: {val_str}", p.line))
            return

        if isinstance(node, FnDecl):
            param_parts: List[str] = []
            for p in node.params:
                p_str = f"{p.name}: {p.type_annotation}"
                if p.default_value is not None:
                    p_str += f" = {self._format_expr(p.default_value)}"
                param_parts.append(p_str)
            params_str = ", ".join(param_parts)
            gen_part = f"<{', '.join(node.generic_params)}>" if node.generic_params else ""
            async_prefix = "async " if node.is_async else ""
            if node.return_type_explicit:
                header = f"{prefix}{async_prefix}fn {node.name}{gen_part}({params_str}) -> {node.return_type}:"
            else:
                header = f"{prefix}{async_prefix}action {node.name}{gen_part}({params_str}):"
            out_lines.append(attach_inline(header, node.line))
            for body_stmt in node.body:
                self._format_stmt(
                    body_stmt,
                    indent_level + 1,
                    out_lines,
                    emit_preceding_comments,
                    attach_inline,
                )
            return

        if isinstance(node, VarDecl):
            if node.is_const:
                kw = "seal"
            elif node.is_change:
                kw = "change"
            else:
                kw = "mut" if node.mutable else "let"
            type_part = f": {node.type_annotation}" if node.type_annotation else ""
            init_str = self._format_expr(node.initializer)
            line = f"{prefix}{kw} {node.name}{type_part} = {init_str}"
            out_lines.append(attach_inline(line, node.line))
            return

        if isinstance(node, AssignStmt):
            target_str = self._format_expr(node.target)
            val_str = self._format_expr(node.value)
            line = f"{prefix}{target_str} {node.operator} {val_str}"
            out_lines.append(attach_inline(line, node.line))
            return

        if isinstance(node, IfStmt):
            for idx, branch in enumerate(node.branches):
                emit_preceding_comments(branch.line, indent_level)
                kw = "if" if idx == 0 else "elif"
                cond_str = self._format_expr(branch.condition)
                out_lines.append(attach_inline(f"{prefix}{kw} {cond_str}:", branch.line))
                for s in branch.body:
                    self._format_stmt(
                        s,
                        indent_level + 1,
                        out_lines,
                        emit_preceding_comments,
                        attach_inline,
                    )
            if node.else_body:
                out_lines.append(f"{prefix}else:")
                for s in node.else_body:
                    self._format_stmt(
                        s,
                        indent_level + 1,
                        out_lines,
                        emit_preceding_comments,
                        attach_inline,
                    )
            return

        if isinstance(node, ForStmt):
            iter_str = self._format_expr(node.iterable)
            out_lines.append(attach_inline(f"{prefix}for {node.iterator_name} in {iter_str}:", node.line))
            for s in node.body:
                self._format_stmt(
                    s,
                    indent_level + 1,
                    out_lines,
                    emit_preceding_comments,
                    attach_inline,
                )
            return

        if isinstance(node, WhileStmt):
            cond_str = self._format_expr(node.condition)
            out_lines.append(attach_inline(f"{prefix}while {cond_str}:", node.line))
            for s in node.body:
                self._format_stmt(
                    s,
                    indent_level + 1,
                    out_lines,
                    emit_preceding_comments,
                    attach_inline,
                )
            return

        if isinstance(node, LoopStmt):
            if node.count_expr is not None:
                cnt_str = self._format_expr(node.count_expr)
                out_lines.append(attach_inline(f"{prefix}loop {cnt_str}:", node.line))
            else:
                out_lines.append(attach_inline(f"{prefix}loop:", node.line))
            for s in node.body:
                self._format_stmt(
                    s,
                    indent_level + 1,
                    out_lines,
                    emit_preceding_comments,
                    attach_inline,
                )
            return

        if isinstance(node, BreakStmt):
            out_lines.append(attach_inline(f"{prefix}break", node.line))
            return

        if isinstance(node, ContinueStmt):
            out_lines.append(attach_inline(f"{prefix}continue", node.line))
            return

        if isinstance(node, MatchStmt):
            subj_str = self._format_expr(node.subject)
            out_lines.append(attach_inline(f"{prefix}match {subj_str}:", node.line))
            arm_prefix = self.indent_unit * (indent_level + 1)
            for arm in node.arms:
                emit_preceding_comments(arm.line, indent_level + 1)
                pat_str = "_" if arm.pattern is None else self._format_expr(arm.pattern)
                if len(arm.body) == 1 and isinstance(
                    arm.body[0], (ExprStmt, ReturnStmt, BreakStmt, ContinueStmt, RaiseStmt, AssignStmt)
                ):
                    inline_lines: List[str] = []
                    self._format_stmt(
                        arm.body[0],
                        indent_level=0,
                        out_lines=inline_lines,
                        emit_preceding_comments=lambda _l, _i: None,
                        attach_inline=lambda txt, _l: txt,
                    )
                    out_lines.append(attach_inline(f"{arm_prefix}{pat_str} => {inline_lines[0]}", arm.line))
                else:
                    out_lines.append(attach_inline(f"{arm_prefix}{pat_str} =>", arm.line))
                    for s in arm.body:
                        self._format_stmt(
                            s,
                            indent_level + 2,
                            out_lines,
                            emit_preceding_comments,
                            attach_inline,
                        )
            return

        if isinstance(node, AttemptStmt):
            out_lines.append(attach_inline(f"{prefix}attempt:", node.line))
            for s in node.try_body:
                self._format_stmt(
                    s,
                    indent_level + 1,
                    out_lines,
                    emit_preceding_comments,
                    attach_inline,
                )
            if node.rescue_body is not None:
                rescue_hdr = f"{prefix}rescue {node.rescue_var}:" if node.rescue_var else f"{prefix}rescue:"
                out_lines.append(rescue_hdr)
                for s in node.rescue_body:
                    self._format_stmt(
                        s,
                        indent_level + 1,
                        out_lines,
                        emit_preceding_comments,
                        attach_inline,
                    )
            if node.ensure_body is not None:
                out_lines.append(f"{prefix}ensure:")
                for s in node.ensure_body:
                    self._format_stmt(
                        s,
                        indent_level + 1,
                        out_lines,
                        emit_preceding_comments,
                        attach_inline,
                    )
            return

        if isinstance(node, RaiseStmt):
            msg_str = self._format_expr(node.message_expr)
            out_lines.append(attach_inline(f"{prefix}raise {msg_str}", node.line))
            return

        if isinstance(node, ReturnStmt):
            if node.value is None:
                out_lines.append(attach_inline(f"{prefix}return", node.line))
            else:
                val_str = self._format_expr(node.value)
                out_lines.append(attach_inline(f"{prefix}return {val_str}", node.line))
            return

        if isinstance(node, ReleaseStmt):
            target_str = self._format_expr(node.target)
            out_lines.append(attach_inline(f"{prefix}release {target_str}", node.line))
            return

        if isinstance(node, ExprStmt):
            expr_str = self._format_expr(node.expression)
            out_lines.append(attach_inline(f"{prefix}{expr_str}", node.line))
            return

    def _format_expr(
        self,
        expr: ASTNode,
        parent_prec: int = 0,
        is_right_child: bool = False,
    ) -> str:
        if isinstance(expr, LiteralExpr):
            if expr.literal_type == "String":
                return json.dumps(str(expr.value))
            if expr.literal_type == "Bool":
                return "true" if expr.value else "false"
            return str(expr.value)

        if isinstance(expr, IdentifierExpr):
            return expr.name

        if isinstance(expr, ListExpr):
            elems = ", ".join(self._format_expr(e) for e in expr.elements)
            return f"[{elems}]"

        if isinstance(expr, TensorExpr):
            inner = self._format_expr(expr.data_expr)
            return f"tensor({inner})"

        if isinstance(expr, RangeExpr):
            op = "..=" if expr.inclusive else ".."
            left_s = self._format_expr(expr.start, parent_prec=5)
            right_s = self._format_expr(expr.end, parent_prec=5)
            res = f"{left_s}{op}{right_s}"
            return f"({res})" if parent_prec > 4 else res

        if isinstance(expr, CastExpr):
            inner = self._format_expr(expr.expr, parent_prec=7)
            res = f"{inner} as {expr.target_type}"
            return f"({res})" if parent_prec > 6 else res

        if isinstance(expr, TryPropagateExpr):
            inner = self._format_expr(expr.expr, parent_prec=9)
            return f"{inner}?"

        if isinstance(expr, OwnershipExpr):
            op_kw = "borrow mut" if expr.op == "borrow_mut" else expr.op
            inner = self._format_expr(expr.operand, parent_prec=8)
            return f"{op_kw} {inner}"

        if isinstance(expr, SpawnExpr):
            inner = self._format_expr(expr.expr, parent_prec=8)
            return f"spawn {inner}"

        if isinstance(expr, AwaitExpr):
            inner = self._format_expr(expr.expr, parent_prec=8)
            return f"await {inner}"

        if isinstance(expr, UnaryExpr):
            unary_prec = 8
            op_str = f"{expr.operator} " if expr.operator == "not" else expr.operator
            inner = self._format_expr(expr.operand, parent_prec=unary_prec)
            res = f"{op_str}{inner}"
            if parent_prec > unary_prec:
                return f"({res})"
            return res

        if isinstance(expr, BinaryExpr):
            my_prec = OPERATOR_PRECEDENCE.get(expr.operator, 5)
            left_str = self._format_expr(expr.left, parent_prec=my_prec, is_right_child=False)
            right_str = self._format_expr(expr.right, parent_prec=my_prec, is_right_child=True)
            combined = f"{left_str} {expr.operator} {right_str}"

            needs_parens = False
            if my_prec < parent_prec:
                needs_parens = True
            elif my_prec == parent_prec and is_right_child and expr.operator != "**":
                needs_parens = True

            return f"({combined})" if needs_parens else combined

        if isinstance(expr, CallExpr):
            callee_str = self._format_expr(expr.callee, parent_prec=9)
            args_list: List[str] = []
            for a in expr.args:
                v_str = self._format_expr(a.value)
                args_list.append(f"{a.name}: {v_str}" if a.name else v_str)
            return f"{callee_str}({', '.join(args_list)})"

        if isinstance(expr, MemberExpr):
            obj_str = self._format_expr(expr.object_expr, parent_prec=9)
            return f"{obj_str}.{expr.property_name}"

        if isinstance(expr, IndexExpr):
            obj_str = self._format_expr(expr.object_expr, parent_prec=9)
            idx_str = self._format_expr(expr.index_expr)
            return f"{obj_str}[{idx_str}]"

        return ""

    @staticmethod
    def _extract_comments(source: str) -> Tuple[Dict[int, str], Dict[int, str]]:
        """
        Scans raw lines and extracts:
          - standalone_comments: {line_1based: "# comment text"}
          - inline_comments: {line_1based: "# trailing comment text"}
        Properly ignores `#` characters inside string literals.
        """
        standalone: Dict[int, str] = {}
        inline: Dict[int, str] = {}

        lines = source.replace("\r\n", "\n").split("\n")
        for idx, raw_line in enumerate(lines, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            if stripped.startswith("#"):
                standalone[idx] = "# " + stripped[1:].strip() if stripped[1:].strip() else "#"
                continue

            in_quote: Optional[str] = None
            escaped = False
            comment_pos: Optional[int] = None
            for i, ch in enumerate(raw_line):
                if escaped:
                    escaped = False
                    continue
                if ch == "\\":
                    escaped = True
                    continue
                if in_quote:
                    if ch == in_quote:
                        in_quote = None
                else:
                    if ch in ('"', "'"):
                        in_quote = ch
                    elif ch == "#":
                        comment_pos = i
                        break

            if comment_pos is not None:
                c_body = raw_line[comment_pos + 1 :].strip()
                inline[idx] = f"# {c_body}" if c_body else "#"

        return standalone, inline

    @staticmethod
    def _verify_semantic_equivalence(orig_ast: Program, formatted_source: str, filename: str) -> None:
        new_tokens = Lexer(formatted_source, filename=filename).tokenize()
        new_ast = Parser(new_tokens, source=formatted_source, filename=filename).parse()

        orig_ir = OBIRGenerator().generate(orig_ast)
        new_ir = OBIRGenerator().generate(new_ast)

        if _strip_line_Nums(orig_ir.instructions) != _strip_line_Nums(new_ir.instructions):
            raise RuntimeError(f"Formatter internal semantic invariance check failed for '{filename}'")


def format_source(source: str, filename: str = "<input>") -> str:
    return ObstacleFormatter().format(source, filename=filename, verify_semantics=True)


def check_formatted(source: str, filename: str = "<input>") -> Tuple[bool, str]:
    formatted = format_source(source, filename=filename)
    normalized_input = source.replace("\r\n", "\n")
    return (normalized_input == formatted, formatted)
