"""OBIR (OBSTACLE Intermediate Representation) 3-address SSA-style generator."""

from dataclasses import dataclass, field
from typing import List, Optional
from compiler.parser.ast_nodes import (
    ASTNode,
    Program,
    FnDecl,
    TypeDecl,
    VarDecl,
    AssignStmt,
    IfStmt,
    ForStmt,
    WhileStmt,
    ReturnStmt,
    ExprStmt,
    LiteralExpr,
    IdentifierExpr,
    BinaryExpr,
    UnaryExpr,
    CallExpr,
    MemberExpr,
    IndexExpr,
    ListExpr,
    TensorExpr,
)


@dataclass
class OBIRInstruction:
    opcode: str
    dest: Optional[str] = None
    operands: List[str] = field(default_factory=list)
    type_tag: str = "Void"
    comment: str = ""

    def format_line(self) -> str:
        ops = ", ".join(self.operands)
        if self.opcode == "LABEL":
            return f"{self.dest}:"
        if self.dest:
            return f"  {self.dest}:{self.type_tag} = {self.opcode} {ops}"
        return f"  {self.opcode} {ops}"

    def to_dict(self) -> dict:
        return {
            "opcode": self.opcode,
            "dest": self.dest,
            "operands": self.operands,
            "type_tag": self.type_tag,
            "formatted": self.format_line(),
        }


@dataclass
class OBIRModule:
    name: str
    instructions: List[OBIRInstruction] = field(default_factory=list)

    def format_ir(self) -> str:
        header = f"; === OBIR Module: {self.name} ==="
        body = "\n".join(inst.format_line() for inst in self.instructions)
        return f"{header}\n{body}"

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "instructions": [i.to_dict() for i in self.instructions],
            "text": self.format_ir(),
        }


class OBIRGenerator:
    """Lowers an OBSTACLE AST into typed OBIR 3-address instructions."""

    def __init__(self) -> None:
        self.temp_counter = 0
        self.label_counter = 0
        self.instructions: List[OBIRInstruction] = []

    def _new_temp(self) -> str:
        self.temp_counter += 1
        return f"%t{self.temp_counter}"

    def _new_label(self, prefix: str = "L") -> str:
        self.label_counter += 1
        return f".{prefix}_{self.label_counter}"

    def _emit(
        self,
        opcode: str,
        dest: Optional[str] = None,
        operands: Optional[List[str]] = None,
        type_tag: str = "Any",
    ) -> OBIRInstruction:
        inst = OBIRInstruction(
            opcode=opcode,
            dest=dest,
            operands=operands or [],
            type_tag=type_tag,
        )
        self.instructions.append(inst)
        return inst

    def generate(self, program: Program) -> OBIRModule:
        mod_name = program.module_decl.name if program.module_decl else "Main"
        self._emit("LABEL", dest=f"module.{mod_name}", type_tag="Module")
        for stmt in program.statements:
            self._lower_stmt(stmt)
        return OBIRModule(name=mod_name, instructions=self.instructions)

    def _lower_stmt(self, node: ASTNode) -> None:
        if isinstance(node, TypeDecl):
            field_desc = [f"{f.name}:{f.type_annotation}" for f in node.fields]
            self._emit("DEF_TYPE", dest=f"@type.{node.name}", operands=field_desc, type_tag="Type")
        elif isinstance(node, FnDecl):
            params_desc = [f"%{p.name}:{p.type_annotation}" for p in node.params]
            self._emit("LABEL", dest=f"fn.{node.name}({', '.join(params_desc)}) -> {node.return_type}")
            for s in node.body:
                self._lower_stmt(s)
            self._emit("END_FN", operands=[node.name], type_tag=node.return_type)
        elif isinstance(node, VarDecl):
            val_reg = self._lower_expr(node.initializer)
            var_type = node.type_annotation or "Auto"
            mode = "MUT_ALLOC" if node.mutable else "LET_BIND"
            self._emit(mode, dest=f"%{node.name}", operands=[val_reg], type_tag=var_type)
        elif isinstance(node, AssignStmt):
            val_reg = self._lower_expr(node.value)
            target_str = (
                f"%{node.target.name}"
                if isinstance(node.target, IdentifierExpr)
                else self._lower_expr(node.target)
            )
            self._emit("STORE", dest=target_str, operands=[node.operator, val_reg], type_tag="Void")
        elif isinstance(node, IfStmt):
            end_label = self._new_label("endif")
            for idx, branch in enumerate(node.branches):
                cond_reg = self._lower_expr(branch.condition)
                next_label = self._new_label(f"branch_{idx + 1}")
                self._emit("BRANCH_FALSE", operands=[cond_reg, next_label])
                for s in branch.body:
                    self._lower_stmt(s)
                self._emit("JUMP", operands=[end_label])
                self._emit("LABEL", dest=next_label)
            if node.else_body:
                for s in node.else_body:
                    self._lower_stmt(s)
            self._emit("LABEL", dest=end_label)
        elif isinstance(node, ForStmt):
            iter_reg = self._lower_expr(node.iterable)
            loop_start = self._new_label("for_loop")
            loop_end = self._new_label("for_end")
            self._emit("ITER_INIT", dest=f"%{node.iterator_name}", operands=[iter_reg], type_tag="Int")
            self._emit("LABEL", dest=loop_start)
            self._emit("ITER_NEXT_OR_JUMP", operands=[f"%{node.iterator_name}", loop_end])
            for s in node.body:
                self._lower_stmt(s)
            self._emit("JUMP", operands=[loop_start])
            self._emit("LABEL", dest=loop_end)
        elif isinstance(node, WhileStmt):
            loop_start = self._new_label("while_start")
            loop_end = self._new_label("while_end")
            self._emit("LABEL", dest=loop_start)
            cond_reg = self._lower_expr(node.condition)
            self._emit("BRANCH_FALSE", operands=[cond_reg, loop_end])
            for s in node.body:
                self._lower_stmt(s)
            self._emit("JUMP", operands=[loop_start])
            self._emit("LABEL", dest=loop_end)
        elif isinstance(node, ReturnStmt):
            if node.value is not None:
                ret_reg = self._lower_expr(node.value)
                self._emit("RET", operands=[ret_reg])
            else:
                self._emit("RET_VOID")
        elif isinstance(node, ExprStmt):
            self._lower_expr(node.expression)

    def _lower_expr(self, expr: ASTNode) -> str:
        if isinstance(expr, LiteralExpr):
            reg = self._new_temp()
            op_map = {
                "Int": "CONST_INT",
                "Float64": "CONST_FLOAT",
                "String": "CONST_STR",
                "Bool": "CONST_BOOL",
            }
            opcode = op_map.get(expr.literal_type, "CONST")
            val_repr = f'"{expr.value}"' if expr.literal_type == "String" else str(expr.value)
            self._emit(opcode, dest=reg, operands=[val_repr], type_tag=expr.literal_type)
            return reg

        if isinstance(expr, IdentifierExpr):
            return f"%{expr.name}"

        if isinstance(expr, UnaryExpr):
            op_reg = self._lower_expr(expr.operand)
            reg = self._new_temp()
            self._emit("UNARY_OP", dest=reg, operands=[expr.operator, op_reg])
            return reg

        if isinstance(expr, BinaryExpr):
            left_reg = self._lower_expr(expr.left)
            right_reg = self._lower_expr(expr.right)
            reg = self._new_temp()
            op_map = {
                "+": "ADD",
                "-": "SUB",
                "*": "MUL",
                "/": "DIV",
                "%": "MOD",
                "**": "POW",
                "@": "MATMUL",
                "==": "CMP_EQ",
                "!=": "CMP_NEQ",
                "<": "CMP_LT",
                "<=": "CMP_LTE",
                ">": "CMP_GT",
                ">=": "CMP_GTE",
                "and": "LOGIC_AND",
                "or": "LOGIC_OR",
            }
            opcode = op_map.get(expr.operator, "BIN_OP")
            self._emit(opcode, dest=reg, operands=[left_reg, right_reg])
            return reg

        if isinstance(expr, CallExpr):
            arg_regs = [self._lower_expr(a.value) for a in expr.args]
            callee_name = (
                expr.callee.name
                if isinstance(expr.callee, IdentifierExpr)
                else self._lower_expr(expr.callee)
            )
            reg = self._new_temp()
            self._emit("CALL", dest=reg, operands=[callee_name, *arg_regs])
            return reg

        if isinstance(expr, ListExpr):
            elem_regs = [self._lower_expr(e) for e in expr.elements]
            reg = self._new_temp()
            self._emit("LIST_NEW", dest=reg, operands=elem_regs, type_tag="List")
            return reg

        if isinstance(expr, TensorExpr):
            data_reg = self._lower_expr(expr.data_expr)
            reg = self._new_temp()
            self._emit("TENSOR_NEW", dest=reg, operands=[data_reg], type_tag="Tensor")
            return reg

        if isinstance(expr, MemberExpr):
            obj_reg = self._lower_expr(expr.object_expr)
            reg = self._new_temp()
            self._emit("GET_FIELD", dest=reg, operands=[obj_reg, expr.property_name])
            return reg

        if isinstance(expr, IndexExpr):
            obj_reg = self._lower_expr(expr.object_expr)
            idx_reg = self._lower_expr(expr.index_expr)
            reg = self._new_temp()
            self._emit("INDEX_GET", dest=reg, operands=[obj_reg, idx_reg])
            return reg

        reg = self._new_temp()
        self._emit("NOOP", dest=reg)
        return reg
