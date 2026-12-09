"""
AST-backed canonical source code formatter for the OBSTACLE language (`obs fmt`).

Features:
  - Reuses the existing OBSTACLE Lexer and Parser.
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
    BinaryExpr,
    CallExpr,
    ExprStmt,
    FnDecl,
    ForStmt,
    IdentifierExpr,
    IfStmt,
    ImportDecl,
    IndexExpr,
    ListExpr,
    LiteralExpr,
    MemberExpr,
    Program,
    ReturnStmt,
    TensorExpr,
    TypeDecl,
    EngineDecl,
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
    "+": 5,
    "-": 5,
    "*": 6,
    "/": 6,
    "%": 6,
    "@": 6,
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
        # 1. Lex and parse with the real compiler pipeline (raises LexerError/ParseError on broken syntax)
        tokens = Lexer(source, filename=filename).tokenize()
        program = Parser(tokens, source=source, filename=filename).parse()

        # 2. Extract standalone comments and inline trailing comments by 1-indexed line number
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

        # Module header
        if program.module_decl:
            m = program.module_decl
            emit_preceding_comments(m.line, 0)
            out_lines.append(attach_inline(f"module {m.name}", m.line))
            if program.statements:
                out_lines.append("")

        # Format top-level statements with logical blank-line grouping
        stmts = program.statements
        for idx, stmt in enumerate(stmts):
            emit_preceding_comments(stmt.line, 0)
            if idx > 0:
                prev = stmts[idx - 1]
                # Separate top-level functions/types or transitions from imports with a blank line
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

        # Emit any trailing standalone comments at the end of the file
        for c_line in sorted(standalone_comments.keys()):
            if c_line not in emitted_comment_lines:
                emitted_comment_lines.add(c_line)
                out_lines.append(standalone_comments[c_line])

        # Collapse multiple consecutive blank lines into at most one blank line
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
            if node.module_path.endswith(".obs") or "/" in node.module_path:
                line = f'{prefix}import "{node.module_path}"'
            else:
                line = f"{prefix}import {node.module_path}"
            out_lines.append(attach_inline(line, node.line))
            return

        if isinstance(node, TypeDecl):
            out_lines.append(attach_inline(f"{prefix}type {node.name}:", node.line))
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
            params_str = ", ".join(f"{p.name}: {p.type_annotation}" for p in node.params)
            header = f"{prefix}fn {node.name}({params_str}) -> {node.return_type}:"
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

        if isinstance(node, ReturnStmt):
            if node.value is None:
                out_lines.append(attach_inline(f"{prefix}return", node.line))
            else:
                val_str = self._format_expr(node.value)
                out_lines.append(attach_inline(f"{prefix}return {val_str}", node.line))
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

            # Find `#` outside string literals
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
