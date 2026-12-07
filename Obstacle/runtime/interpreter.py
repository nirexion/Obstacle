"""OBSTACLE Runtime Environment, Tensor Engine prototype, and Tree-Walk Interpreter."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from compiler.diagnostics.errors import ObstacleRuntimeError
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


class _ReturnSignal(Exception):
    def __init__(self, value: Any) -> None:
        self.value = value


@dataclass
class ObstacleStructInstance:
    type_name: str
    fields: Dict[str, Any]

    def __repr__(self) -> str:
        pairs = ", ".join(f"{k}: {format_obstacle_value(v)}" for k, v in self.fields.items())
        return f"{self.type_name}({pairs})"


class ObstacleTensor:
    """First-class Tensor value in the OBSTACLE Runtime & Intelligence engine."""

    def __init__(self, data: Any) -> None:
        if isinstance(data, ObstacleTensor):
            self.data = data.data
        elif isinstance(data, list):
            self.data = [float(x) if isinstance(x, (int, float)) else x for x in data]
        else:
            raise TypeError("tensor(...) requires a list of numbers")

    @property
    def shape(self) -> List[int]:
        if isinstance(self.data, list) and self.data and isinstance(self.data[0], list):
            return [len(self.data), len(self.data[0])]
        return [len(self.data)]

    @property
    def size(self) -> int:
        s = 1
        for dim in self.shape:
            s *= dim
        return s

    @property
    def ndim(self) -> int:
        return len(self.shape)

    def _elementwise(self, other: Any, fn: Any) -> "ObstacleTensor":
        if isinstance(other, ObstacleTensor):
            if len(self.data) != len(other.data):
                raise ValueError(f"Tensor shape mismatch: {self.shape} vs {other.shape}")
            return ObstacleTensor([fn(a, b) for a, b in zip(self.data, other.data)])
        if isinstance(other, (int, float)):
            return ObstacleTensor([fn(a, float(other)) for a in self.data])
        raise TypeError("Unsupported operand for Tensor operation")

    def matmul(self, other: "ObstacleTensor") -> float:
        if len(self.data) != len(other.data):
            raise ValueError(f"Tensor dot product shape mismatch: {self.shape} vs {other.shape}")
        return sum(float(a) * float(b) for a, b in zip(self.data, other.data))

    def __repr__(self) -> str:
        formatted = ", ".join(
            f"{x:.4f}".rstrip("0").rstrip(".") if isinstance(x, float) else str(x)
            for x in self.data
        )
        return f"Tensor([{formatted}])"


def format_obstacle_value(val: Any) -> str:
    if val is None:
        return "Void"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, list):
        return "[" + ", ".join(format_obstacle_value(v) for v in val) + "]"
    return str(val)


class Environment:
    def __init__(self, parent: Optional["Environment"] = None) -> None:
        self.parent = parent
        self.values: Dict[str, Any] = {}
        self.mutability: Dict[str, bool] = {}

    def define(self, name: str, value: Any, mutable: bool = False) -> None:
        self.values[name] = value
        self.mutability[name] = mutable

    def get(self, name: str, node: ASTNode, filename: str) -> Any:
        if name in self.values:
            return self.values[name]
        if self.parent is not None:
            return self.parent.get(name, node, filename)
        raise ObstacleRuntimeError(
            f"Undefined identifier '{name}'",
            line=node.line,
            column=node.column,
            filename=filename,
        )

    def assign(self, name: str, value: Any, node: ASTNode, filename: str) -> None:
        if name in self.values:
            if not self.mutability.get(name, False):
                raise ObstacleRuntimeError(
                    f"Cannot reassign immutable variable '{name}' declared with 'let'",
                    line=node.line,
                    column=node.column,
                    filename=filename,
                )
            self.values[name] = value
            return
        if self.parent is not None:
            self.parent.assign(name, value, node, filename)
            return
        raise ObstacleRuntimeError(
            f"Undefined variable '{name}' in assignment",
            line=node.line,
            column=node.column,
            filename=filename,
        )


@dataclass
class ExecutionResult:
    stdout: List[str] = field(default_factory=list)
    return_value: Any = None
    globals_snapshot: Dict[str, str] = field(default_factory=dict)
    step_count: int = 0

    @property
    def output_text(self) -> str:
        return "\n".join(self.stdout)

    def to_dict(self) -> dict:
        return {
            "stdout": self.stdout,
            "output_text": self.output_text,
            "return_value": format_obstacle_value(self.return_value),
            "globals": self.globals_snapshot,
            "step_count": self.step_count,
        }


class Interpreter:
    """Executes a parsed and type-checked OBSTACLE AST without delegating to Python eval()."""

    MAX_STEPS = 50_000

    def __init__(self, source: str = "", filename: str = "<input>") -> None:
        self.source_lines = source.replace("\r\n", "\n").split("\n") if source else []
        self.filename = filename
        self.global_env = Environment()
        self.functions: Dict[str, FnDecl] = {}
        self.types: Dict[str, TypeDecl] = {}
        self.stdout: List[str] = []
        self.step_count = 0

    def execute(self, program: Program) -> ExecutionResult:
        for stmt in program.statements:
            self._exec_stmt(stmt, self.global_env)

        snapshot: Dict[str, str] = {}
        for k, v in self.global_env.values.items():
            snapshot[k] = format_obstacle_value(v)

        return ExecutionResult(
            stdout=self.stdout,
            globals_snapshot=snapshot,
            step_count=self.step_count,
        )

    def _tick(self, node: ASTNode) -> None:
        self.step_count += 1
        if self.step_count > self.MAX_STEPS:
            raise ObstacleRuntimeError(
                f"Execution step budget ({self.MAX_STEPS} operations) exceeded — check for infinite recursion or loop",
                line=node.line,
                column=node.column,
                filename=self.filename,
            )

    def _exec_stmt(self, node: ASTNode, env: Environment) -> None:
        self._tick(node)

        if isinstance(node, TypeDecl):
            self.types[node.name] = node
            return

        if isinstance(node, FnDecl):
            self.functions[node.name] = node
            return

        if isinstance(node, VarDecl):
            val = self._eval_expr(node.initializer, env)
            env.define(node.name, val, mutable=node.mutable)
            return

        if isinstance(node, AssignStmt):
            rhs = self._eval_expr(node.value, env)
            if isinstance(node.target, IdentifierExpr):
                name = node.target.name
                if node.operator == "=":
                    env.assign(name, rhs, node, self.filename)
                else:
                    curr = env.get(name, node.target, self.filename)
                    op = node.operator[0]
                    updated = self._apply_binary_op(op, curr, rhs, node)
                    env.assign(name, updated, node, self.filename)
            elif isinstance(node.target, MemberExpr):
                obj = self._eval_expr(node.target.object_expr, env)
                if isinstance(obj, ObstacleStructInstance):
                    obj.fields[node.target.property_name] = rhs
                else:
                    raise ObstacleRuntimeError(
                        "Cannot assign property on non-struct value",
                        line=node.line,
                        column=node.column,
                        filename=self.filename,
                    )
            elif isinstance(node.target, IndexExpr):
                arr = self._eval_expr(node.target.object_expr, env)
                idx = self._eval_expr(node.target.index_expr, env)
                if isinstance(arr, list) and isinstance(idx, int):
                    arr[idx] = rhs
            return

        if isinstance(node, IfStmt):
            for branch in node.branches:
                cond_val = self._eval_expr(branch.condition, env)
                if bool(cond_val):
                    branch_env = Environment(parent=env)
                    for s in branch.body:
                        self._exec_stmt(s, branch_env)
                    return
            if node.else_body is not None:
                else_env = Environment(parent=env)
                for s in node.else_body:
                    self._exec_stmt(s, else_env)
            return

        if isinstance(node, ForStmt):
            iterable_val = self._eval_expr(node.iterable, env)
            items = iterable_val.data if isinstance(iterable_val, ObstacleTensor) else iterable_val
            if not isinstance(items, list):
                raise ObstacleRuntimeError(
                    "For-loop target is not iterable",
                    line=node.line,
                    column=node.column,
                    filename=self.filename,
                )
            for item in items:
                loop_env = Environment(parent=env)
                loop_env.define(node.iterator_name, item, mutable=False)
                for s in node.body:
                    self._exec_stmt(s, loop_env)
            return

        if isinstance(node, WhileStmt):
            while bool(self._eval_expr(node.condition, env)):
                self._tick(node)
                loop_env = Environment(parent=env)
                for s in node.body:
                    self._exec_stmt(s, loop_env)
            return

        if isinstance(node, ReturnStmt):
            val = self._eval_expr(node.value, env) if node.value is not None else None
            raise _ReturnSignal(val)

        if isinstance(node, ExprStmt):
            self._eval_expr(node.expression, env)
            return

    def _eval_expr(self, expr: ASTNode, env: Environment) -> Any:
        self._tick(expr)

        if isinstance(expr, LiteralExpr):
            return expr.value

        if isinstance(expr, IdentifierExpr):
            return env.get(expr.name, expr, self.filename)

        if isinstance(expr, ListExpr):
            return [self._eval_expr(e, env) for e in expr.elements]

        if isinstance(expr, TensorExpr):
            raw = self._eval_expr(expr.data_expr, env)
            try:
                return ObstacleTensor(raw)
            except Exception as exc:
                raise ObstacleRuntimeError(
                    str(exc), line=expr.line, column=expr.column, filename=self.filename
                ) from exc

        if isinstance(expr, UnaryExpr):
            val = self._eval_expr(expr.operand, env)
            if expr.operator == "not":
                return not bool(val)
            if expr.operator == "-":
                if isinstance(val, ObstacleTensor):
                    return val._elementwise(-1.0, lambda a, b: a * b)
                return -val
            if expr.operator == "+":
                return +val

        if isinstance(expr, BinaryExpr):
            if expr.operator == "and":
                left_val = self._eval_expr(expr.left, env)
                return bool(left_val) and bool(self._eval_expr(expr.right, env))
            if expr.operator == "or":
                left_val = self._eval_expr(expr.left, env)
                return bool(left_val) or bool(self._eval_expr(expr.right, env))

            left_val = self._eval_expr(expr.left, env)
            right_val = self._eval_expr(expr.right, env)
            return self._apply_binary_op(expr.operator, left_val, right_val, expr)

        if isinstance(expr, CallExpr):
            return self._eval_call(expr, env)

        if isinstance(expr, MemberExpr):
            obj = self._eval_expr(expr.object_expr, env)
            if isinstance(obj, ObstacleStructInstance):
                if expr.property_name in obj.fields:
                    return obj.fields[expr.property_name]
                raise ObstacleRuntimeError(
                    f"Field '{expr.property_name}' does not exist on '{obj.type_name}'",
                    line=expr.line,
                    column=expr.column,
                    filename=self.filename,
                )
            if isinstance(obj, ObstacleTensor):
                if expr.property_name == "shape":
                    return obj.shape
                if expr.property_name == "size":
                    return obj.size
                if expr.property_name == "ndim":
                    return obj.ndim
            raise ObstacleRuntimeError(
                f"Cannot access property '{expr.property_name}'",
                line=expr.line,
                column=expr.column,
                filename=self.filename,
            )

        if isinstance(expr, IndexExpr):
            obj = self._eval_expr(expr.object_expr, env)
            idx = self._eval_expr(expr.index_expr, env)
            target_list = obj.data if isinstance(obj, ObstacleTensor) else obj
            if isinstance(target_list, list) and isinstance(idx, int):
                if 0 <= idx < len(target_list):
                    return target_list[idx]
                raise ObstacleRuntimeError(
                    f"Index {idx} out of bounds for length {len(target_list)}",
                    line=expr.line,
                    column=expr.column,
                    filename=self.filename,
                )
            raise ObstacleRuntimeError(
                "Invalid index operation",
                line=expr.line,
                column=expr.column,
                filename=self.filename,
            )

        return None

    def _apply_binary_op(self, op: str, left: Any, right: Any, node: ASTNode) -> Any:
        try:
            if isinstance(left, ObstacleTensor) or isinstance(right, ObstacleTensor):
                t_left = left if isinstance(left, ObstacleTensor) else ObstacleTensor([left] * len(right.data))
                if op == "+":
                    return t_left._elementwise(right, lambda a, b: a + b)
                if op == "-":
                    return t_left._elementwise(right, lambda a, b: a - b)
                if op == "*":
                    return t_left._elementwise(right, lambda a, b: a * b)
                if op == "/":
                    return t_left._elementwise(right, lambda a, b: a / b)
                if op == "@":
                    if not isinstance(right, ObstacleTensor):
                        raise ValueError("Matrix/dot product '@' requires two Tensors")
                    return t_left.matmul(right)

            if op == "+":
                if isinstance(left, str) and isinstance(right, str):
                    return left + right
                return left + right
            if op == "-":
                return left - right
            if op == "*":
                return left * right
            if op == "/":
                if right == 0:
                    raise ObstacleRuntimeError(
                        "Division by zero",
                        line=node.line,
                        column=node.column,
                        filename=self.filename,
                    )
                if isinstance(left, int) and isinstance(right, int) and left % right == 0:
                    return left // right
                return left / right
            if op == "%":
                if right == 0:
                    raise ObstacleRuntimeError(
                        "Modulo by zero",
                        line=node.line,
                        column=node.column,
                        filename=self.filename,
                    )
                return left % right
            if op == "**":
                return left ** right
            if op == "==":
                return left == right
            if op == "!=":
                return left != right
            if op == "<":
                return left < right
            if op == "<=":
                return left <= right
            if op == ">":
                return left > right
            if op == ">=":
                return left >= right
        except ObstacleRuntimeError:
            raise
        except Exception as exc:
            raise ObstacleRuntimeError(
                f"Runtime error in '{op}': {exc}",
                line=node.line,
                column=node.column,
                filename=self.filename,
            ) from exc

        raise ObstacleRuntimeError(
            f"Unsupported binary operator '{op}'",
            line=node.line,
            column=node.column,
            filename=self.filename,
        )

    def _eval_call(self, expr: CallExpr, env: Environment) -> Any:
        if not isinstance(expr.callee, IdentifierExpr):
            raise ObstacleRuntimeError(
                "Call target must be a function or custom type identifier",
                line=expr.line,
                column=expr.column,
                filename=self.filename,
            )

        name = expr.callee.name
        arg_vals = [self._eval_expr(a.value, env) for a in expr.args]

        # Built-in standard library functions
        if name == "print":
            rendered = " ".join(format_obstacle_value(v) for v in arg_vals)
            self.stdout.append(rendered)
            return None
        if name == "range":
            if len(arg_vals) == 1:
                return list(range(int(arg_vals[0])))
            if len(arg_vals) == 2:
                return list(range(int(arg_vals[0]), int(arg_vals[1])))
            if len(arg_vals) == 3:
                return list(range(int(arg_vals[0]), int(arg_vals[1]), int(arg_vals[2])))
            raise ObstacleRuntimeError("range() expects 1 to 3 integer arguments", expr.line, expr.column)
        if name == "len":
            target = arg_vals[0]
            if isinstance(target, ObstacleTensor):
                return len(target.data)
            return len(target)
        if name == "str":
            return format_obstacle_value(arg_vals[0])
        if name == "int":
            return int(arg_vals[0])
        if name == "float":
            return float(arg_vals[0])
        if name == "abs":
            return abs(arg_vals[0])
        if name == "sum":
            target = arg_vals[0].data if isinstance(arg_vals[0], ObstacleTensor) else arg_vals[0]
            return sum(target)
        if name == "min":
            target = arg_vals[0].data if isinstance(arg_vals[0], ObstacleTensor) else arg_vals[0]
            return min(target)
        if name == "max":
            target = arg_vals[0].data if isinstance(arg_vals[0], ObstacleTensor) else arg_vals[0]
            return max(target)

        # Custom type construction
        if name in self.types:
            t_decl = self.types[name]
            fields: Dict[str, Any] = {}
            for idx, f_decl in enumerate(t_decl.fields):
                if idx < len(expr.args):
                    arg_obj = expr.args[idx]
                    field_key = arg_obj.name if arg_obj.name else f_decl.name
                    fields[field_key] = arg_vals[idx]
            return ObstacleStructInstance(type_name=name, fields=fields)

        # User-defined function execution
        if name in self.functions:
            fn_decl = self.functions[name]
            if len(arg_vals) != len(fn_decl.params):
                raise ObstacleRuntimeError(
                    f"Function '{name}' expected {len(fn_decl.params)} arguments, got {len(arg_vals)}",
                    line=expr.line,
                    column=expr.column,
                    filename=self.filename,
                )
            fn_env = Environment(parent=self.global_env)
            for param, val in zip(fn_decl.params, arg_vals):
                fn_env.define(param.name, val, mutable=False)

            try:
                for s in fn_decl.body:
                    self._exec_stmt(s, fn_env)
            except _ReturnSignal as sig:
                return sig.value
            return None

        raise ObstacleRuntimeError(
            f"Undefined function '{name}'",
            line=expr.line,
            column=expr.column,
            filename=self.filename,
        )
