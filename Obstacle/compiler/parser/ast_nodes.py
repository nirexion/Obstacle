"""Abstract Syntax Tree (AST) node definitions for the OBSTACLE language."""

from dataclasses import dataclass, field
from typing import Any, List, Optional


@dataclass
class ASTNode:
    line: int
    column: int

    def to_dict(self) -> dict:
        return {"kind": self.__class__.__name__, "line": self.line, "column": self.column}


@dataclass
class ModuleDecl(ASTNode):
    name: str

    def to_dict(self) -> dict:
        return {"kind": "ModuleDecl", "name": self.name, "line": self.line, "column": self.column}


@dataclass
class ImportDecl(ASTNode):
    module_path: str
    alias: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "kind": "ImportDecl",
            "module_path": self.module_path,
            "alias": self.alias,
            "line": self.line,
            "column": self.column,
        }


@dataclass
class Param:
    name: str
    type_annotation: str = "Any"
    line: int = 1
    column: int = 1
    default_value: Optional[ASTNode] = None

    def to_dict(self) -> dict:
        data = {
            "kind": "Param",
            "name": self.name,
            "type_annotation": self.type_annotation,
            "line": self.line,
            "column": self.column,
        }
        if self.default_value is not None:
            data["default_value"] = self.default_value.to_dict()
        return data


@dataclass
class FnDecl(ASTNode):
    name: str
    params: List[Param]
    return_type: str
    body: List[ASTNode]
    return_type_explicit: bool = True
    generic_params: List[str] = field(default_factory=list)
    is_async: bool = False

    def to_dict(self) -> dict:
        data = {
            "kind": "FnDecl",
            "name": self.name,
            "params": [p.to_dict() for p in self.params],
            "return_type": self.return_type,
            "body": [s.to_dict() for s in self.body],
            "line": self.line,
            "column": self.column,
        }
        if self.generic_params:
            data["generic_params"] = self.generic_params
        if self.is_async:
            data["is_async"] = True
        return data


@dataclass
class FieldDecl:
    name: str
    type_annotation: str
    line: int
    column: int

    def to_dict(self) -> dict:
        return {
            "kind": "FieldDecl",
            "name": self.name,
            "type_annotation": self.type_annotation,
            "line": self.line,
            "column": self.column,
        }


@dataclass
class TypeDecl(ASTNode):
    name: str
    fields: List[FieldDecl]
    generic_params: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        data = {
            "kind": "TypeDecl",
            "name": self.name,
            "fields": [f.to_dict() for f in self.fields],
            "line": self.line,
            "column": self.column,
        }
        if self.generic_params:
            data["generic_params"] = self.generic_params
        return data


@dataclass
class EnginePropDecl:
    name: str
    value: ASTNode
    line: int
    column: int

    def to_dict(self) -> dict:
        return {
            "kind": "EnginePropDecl",
            "name": self.name,
            "value": self.value.to_dict(),
            "line": self.line,
            "column": self.column,
        }


@dataclass
class EngineDecl(ASTNode):
    decl_kind: str  # "world", "agent", "npc"
    name: str
    properties: List[EnginePropDecl]
    use_braces: bool = True

    def to_dict(self) -> dict:
        return {
            "kind": "EngineDecl",
            "decl_kind": self.decl_kind,
            "name": self.name,
            "properties": [p.to_dict() for p in self.properties],
            "use_braces": self.use_braces,
            "line": self.line,
            "column": self.column,
        }


@dataclass
class VarDecl(ASTNode):
    name: str
    mutable: bool
    type_annotation: Optional[str]
    initializer: ASTNode
    is_const: bool = False
    is_change: bool = False
    is_reassignment: bool = False

    def to_dict(self) -> dict:
        data = {
            "kind": "VarDecl",
            "name": self.name,
            "mutable": self.mutable,
            "type_annotation": self.type_annotation,
            "initializer": self.initializer.to_dict(),
            "line": self.line,
            "column": self.column,
        }
        if self.is_const:
            data["is_const"] = True
        return data


@dataclass
class AssignStmt(ASTNode):
    target: ASTNode
    operator: str
    value: ASTNode

    def to_dict(self) -> dict:
        return {
            "kind": "AssignStmt",
            "target": self.target.to_dict(),
            "operator": self.operator,
            "value": self.value.to_dict(),
            "line": self.line,
            "column": self.column,
        }


@dataclass
class IfBranch:
    condition: ASTNode
    body: List[ASTNode]
    line: int
    column: int

    def to_dict(self) -> dict:
        return {
            "condition": self.condition.to_dict(),
            "body": [s.to_dict() for s in self.body],
            "line": self.line,
            "column": self.column,
        }


@dataclass
class IfStmt(ASTNode):
    branches: List[IfBranch]
    else_body: Optional[List[ASTNode]] = None

    def to_dict(self) -> dict:
        return {
            "kind": "IfStmt",
            "branches": [b.to_dict() for b in self.branches],
            "else_body": [s.to_dict() for s in self.else_body] if self.else_body else None,
            "line": self.line,
            "column": self.column,
        }


@dataclass
class ForStmt(ASTNode):
    iterator_name: str
    iterable: ASTNode
    body: List[ASTNode]

    def to_dict(self) -> dict:
        return {
            "kind": "ForStmt",
            "iterator_name": self.iterator_name,
            "iterable": self.iterable.to_dict(),
            "body": [s.to_dict() for s in self.body],
            "line": self.line,
            "column": self.column,
        }


@dataclass
class WhileStmt(ASTNode):
    condition: ASTNode
    body: List[ASTNode]

    def to_dict(self) -> dict:
        return {
            "kind": "WhileStmt",
            "condition": self.condition.to_dict(),
            "body": [s.to_dict() for s in self.body],
            "line": self.line,
            "column": self.column,
        }


@dataclass
class LoopStmt(ASTNode):
    count_expr: Optional[ASTNode]
    body: List[ASTNode]

    def to_dict(self) -> dict:
        return {
            "kind": "LoopStmt",
            "count_expr": self.count_expr.to_dict() if self.count_expr else None,
            "body": [s.to_dict() for s in self.body],
            "line": self.line,
            "column": self.column,
        }


@dataclass
class BreakStmt(ASTNode):
    def to_dict(self) -> dict:
        return {"kind": "BreakStmt", "line": self.line, "column": self.column}


@dataclass
class ContinueStmt(ASTNode):
    def to_dict(self) -> dict:
        return {"kind": "ContinueStmt", "line": self.line, "column": self.column}


@dataclass
class MatchArm:
    pattern: Optional[ASTNode]  # None represents wildcard (`_` or `otherwise`)
    body: List[ASTNode]
    line: int
    column: int

    def to_dict(self) -> dict:
        return {
            "pattern": self.pattern.to_dict() if self.pattern else "_",
            "body": [s.to_dict() for s in self.body],
            "line": self.line,
            "column": self.column,
        }


@dataclass
class MatchStmt(ASTNode):
    subject: ASTNode
    arms: List[MatchArm]

    def to_dict(self) -> dict:
        return {
            "kind": "MatchStmt",
            "subject": self.subject.to_dict(),
            "arms": [a.to_dict() for a in self.arms],
            "line": self.line,
            "column": self.column,
        }


@dataclass
class AttemptStmt(ASTNode):
    try_body: List[ASTNode]
    rescue_var: Optional[str] = None
    rescue_body: Optional[List[ASTNode]] = None
    ensure_body: Optional[List[ASTNode]] = None

    def to_dict(self) -> dict:
        return {
            "kind": "AttemptStmt",
            "try_body": [s.to_dict() for s in self.try_body],
            "rescue_var": self.rescue_var,
            "rescue_body": [s.to_dict() for s in self.rescue_body] if self.rescue_body is not None else None,
            "ensure_body": [s.to_dict() for s in self.ensure_body] if self.ensure_body is not None else None,
            "line": self.line,
            "column": self.column,
        }


@dataclass
class RaiseStmt(ASTNode):
    message_expr: ASTNode

    def to_dict(self) -> dict:
        return {
            "kind": "RaiseStmt",
            "message": self.message_expr.to_dict(),
            "line": self.line,
            "column": self.column,
        }


@dataclass
class ReturnStmt(ASTNode):
    value: Optional[ASTNode] = None

    def to_dict(self) -> dict:
        return {
            "kind": "ReturnStmt",
            "value": self.value.to_dict() if self.value else None,
            "line": self.line,
            "column": self.column,
        }


@dataclass
class ExprStmt(ASTNode):
    expression: ASTNode

    def to_dict(self) -> dict:
        return {
            "kind": "ExprStmt",
            "expression": self.expression.to_dict(),
            "line": self.line,
            "column": self.column,
        }


@dataclass
class LiteralExpr(ASTNode):
    value: Any
    literal_type: str  # "Int", "Float64", "String", "Bool"

    def to_dict(self) -> dict:
        return {
            "kind": "LiteralExpr",
            "value": self.value,
            "literal_type": self.literal_type,
            "line": self.line,
            "column": self.column,
        }


@dataclass
class IdentifierExpr(ASTNode):
    name: str

    def to_dict(self) -> dict:
        return {
            "kind": "IdentifierExpr",
            "name": self.name,
            "line": self.line,
            "column": self.column,
        }


@dataclass
class BinaryExpr(ASTNode):
    left: ASTNode
    operator: str
    right: ASTNode

    def to_dict(self) -> dict:
        return {
            "kind": "BinaryExpr",
            "operator": self.operator,
            "left": self.left.to_dict(),
            "right": self.right.to_dict(),
            "line": self.line,
            "column": self.column,
        }


@dataclass
class UnaryExpr(ASTNode):
    operator: str
    operand: ASTNode

    def to_dict(self) -> dict:
        return {
            "kind": "UnaryExpr",
            "operator": self.operator,
            "operand": self.operand.to_dict(),
            "line": self.line,
            "column": self.column,
        }


@dataclass
class RangeExpr(ASTNode):
    start: ASTNode
    end: ASTNode
    inclusive: bool = False

    def to_dict(self) -> dict:
        return {
            "kind": "RangeExpr",
            "start": self.start.to_dict(),
            "end": self.end.to_dict(),
            "inclusive": self.inclusive,
            "line": self.line,
            "column": self.column,
        }


@dataclass
class CastExpr(ASTNode):
    expr: ASTNode
    target_type: str

    def to_dict(self) -> dict:
        return {
            "kind": "CastExpr",
            "expr": self.expr.to_dict(),
            "target_type": self.target_type,
            "line": self.line,
            "column": self.column,
        }


@dataclass
class TryPropagateExpr(ASTNode):
    expr: ASTNode

    def to_dict(self) -> dict:
        return {
            "kind": "TryPropagateExpr",
            "expr": self.expr.to_dict(),
            "line": self.line,
            "column": self.column,
        }


@dataclass
class CallArg:
    value: ASTNode
    name: Optional[str] = None

    def to_dict(self) -> dict:
        return {"name": self.name, "value": self.value.to_dict()}


@dataclass
class CallExpr(ASTNode):
    callee: ASTNode
    args: List[CallArg]

    def to_dict(self) -> dict:
        return {
            "kind": "CallExpr",
            "callee": self.callee.to_dict(),
            "args": [a.to_dict() for a in self.args],
            "line": self.line,
            "column": self.column,
        }


@dataclass
class MemberExpr(ASTNode):
    object_expr: ASTNode
    property_name: str

    def to_dict(self) -> dict:
        return {
            "kind": "MemberExpr",
            "object": self.object_expr.to_dict(),
            "property": self.property_name,
            "line": self.line,
            "column": self.column,
        }


@dataclass
class IndexExpr(ASTNode):
    object_expr: ASTNode
    index_expr: ASTNode

    def to_dict(self) -> dict:
        return {
            "kind": "IndexExpr",
            "object": self.object_expr.to_dict(),
            "index": self.index_expr.to_dict(),
            "line": self.line,
            "column": self.column,
        }


@dataclass
class ListExpr(ASTNode):
    elements: List[ASTNode]

    def to_dict(self) -> dict:
        return {
            "kind": "ListExpr",
            "elements": [e.to_dict() for e in self.elements],
            "line": self.line,
            "column": self.column,
        }


@dataclass
class TensorExpr(ASTNode):
    data_expr: ASTNode

    def to_dict(self) -> dict:
        return {
            "kind": "TensorExpr",
            "data": self.data_expr.to_dict(),
            "line": self.line,
            "column": self.column,
        }


@dataclass
class OwnershipExpr(ASTNode):
    op: str  # "own", "borrow", "borrow_mut", "share"
    operand: ASTNode

    def to_dict(self) -> dict:
        return {
            "kind": "OwnershipExpr",
            "op": self.op,
            "operand": self.operand.to_dict(),
            "line": self.line,
            "column": self.column,
        }


@dataclass
class ReleaseStmt(ASTNode):
    target: ASTNode

    def to_dict(self) -> dict:
        return {
            "kind": "ReleaseStmt",
            "target": self.target.to_dict(),
            "line": self.line,
            "column": self.column,
        }


@dataclass
class SpawnExpr(ASTNode):
    expr: ASTNode

    def to_dict(self) -> dict:
        return {
            "kind": "SpawnExpr",
            "expr": self.expr.to_dict(),
            "line": self.line,
            "column": self.column,
        }


@dataclass
class AwaitExpr(ASTNode):
    expr: ASTNode

    def to_dict(self) -> dict:
        return {
            "kind": "AwaitExpr",
            "expr": self.expr.to_dict(),
            "line": self.line,
            "column": self.column,
        }


@dataclass
class Program(ASTNode):
    module_decl: Optional[ModuleDecl] = None
    statements: List[ASTNode] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "kind": "Program",
            "module": self.module_decl.to_dict() if self.module_decl else None,
            "statements": [s.to_dict() for s in self.statements],
            "line": self.line,
            "column": self.column,
        }
