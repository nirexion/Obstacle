"""Semantic analyzer, lexical symbol table, and static type checker for OBSTACLE."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from compiler.diagnostics.errors import SemanticError
from compiler.parser.ast_nodes import (
    ASTNode,
    Program,
    FnDecl,
    TypeDecl,
    EngineDecl,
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

INTEGER_TYPES = {"Int", "Int8", "Int16", "Int32", "Int64", "Byte"}
FLOAT_TYPES = {"Float", "Float16", "Float32", "Float64"}
NUMERIC_TYPES = INTEGER_TYPES | FLOAT_TYPES


def normalize_type(type_name: str) -> str:
    if type_name == "Float":
        return "Float64"
    return type_name


def is_type_compatible(expected: str, actual: str) -> bool:
    exp = normalize_type(expected)
    act = normalize_type(actual)
    if exp == "Any" or act == "Any":
        return True
    if exp == act:
        return True
    if exp in INTEGER_TYPES and act in INTEGER_TYPES:
        return True
    if exp in FLOAT_TYPES and (act in NUMERIC_TYPES or act == "Tensor"):
        return True
    if exp.startswith("List") and act == "List[Any]":
        return True
    return False


@dataclass
class Symbol:
    name: str
    kind: str  # "variable", "parameter", "function", "type", "builtin"
    type_name: str
    mutable: bool
    scope_name: str
    line: int
    column: int
    param_types: List[str] = field(default_factory=list)
    fields: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "kind": self.kind,
            "type": self.type_name,
            "mutable": self.mutable,
            "scope": self.scope_name,
            "line": self.line,
            "column": self.column,
            "param_types": self.param_types,
            "fields": self.fields,
        }


class SymbolTable:
    def __init__(self, scope_name: str = "global", parent: Optional["SymbolTable"] = None) -> None:
        self.scope_name = scope_name
        self.parent = parent
        self.symbols: Dict[str, Symbol] = {}

    def define(self, symbol: Symbol) -> None:
        self.symbols[symbol.name] = symbol

    def resolve_local(self, name: str) -> Optional[Symbol]:
        return self.symbols.get(name)

    def resolve(self, name: str) -> Optional[Symbol]:
        if name in self.symbols:
            return self.symbols[name]
        if self.parent is not None:
            return self.parent.resolve(name)
        return None


class SemanticAnalyzer:
    def __init__(self, source: str = "", filename: str = "<input>") -> None:
        self.source_lines = source.replace("\r\n", "\n").split("\n") if source else []
        self.filename = filename
        self.global_scope = SymbolTable("global")
        self.current_scope = self.global_scope
        self.recorded_symbols: List[Symbol] = []
        self.current_function_return: Optional[str] = None
        self.current_function_has_return: bool = False
        self._register_builtins()

    def _source_line(self, line_num: int) -> Optional[str]:
        if 1 <= line_num <= len(self.source_lines):
            return self.source_lines[line_num - 1]
        return None

    def _error(self, message: str, node: ASTNode) -> SemanticError:
        return SemanticError(
            message=message,
            line=node.line,
            column=node.column,
            source_line=self._source_line(node.line),
            filename=self.filename,
        )

    def _register_builtins(self) -> None:
        builtins = [
            Symbol("print", "builtin", "Void", False, "builtin", 0, 0, ["Any"]),
            Symbol("range", "builtin", "List[Int]", False, "builtin", 0, 0, ["Int"]),
            Symbol("len", "builtin", "Int", False, "builtin", 0, 0, ["Any"]),
            Symbol("str", "builtin", "String", False, "builtin", 0, 0, ["Any"]),
            Symbol("int", "builtin", "Int", False, "builtin", 0, 0, ["Any"]),
            Symbol("float", "builtin", "Float64", False, "builtin", 0, 0, ["Any"]),
            Symbol("abs", "builtin", "Float64", False, "builtin", 0, 0, ["Any"]),
            Symbol("sum", "builtin", "Float64", False, "builtin", 0, 0, ["Any"]),
            Symbol("min", "builtin", "Float64", False, "builtin", 0, 0, ["Any"]),
            Symbol("max", "builtin", "Float64", False, "builtin", 0, 0, ["Any"]),
            # Generation 1 Math Library Built-ins
            Symbol("vec2", "builtin", "Vec2", False, "builtin", 0, 0, ["Float64", "Float64"]),
            Symbol("vec3", "builtin", "Vec3", False, "builtin", 0, 0, ["Float64", "Float64", "Float64"]),
            Symbol("vec3_add", "builtin", "Vec3", False, "builtin", 0, 0, ["Vec3", "Vec3"]),
            Symbol("vec3_sub", "builtin", "Vec3", False, "builtin", 0, 0, ["Vec3", "Vec3"]),
            Symbol("vec3_scale", "builtin", "Vec3", False, "builtin", 0, 0, ["Vec3", "Float64"]),
            Symbol("vec3_dot", "builtin", "Float64", False, "builtin", 0, 0, ["Vec3", "Vec3"]),
            Symbol("vec3_cross", "builtin", "Vec3", False, "builtin", 0, 0, ["Vec3", "Vec3"]),
            Symbol("vec3_length", "builtin", "Float64", False, "builtin", 0, 0, ["Vec3"]),
            Symbol("vec3_distance", "builtin", "Float64", False, "builtin", 0, 0, ["Vec3", "Vec3"]),
            Symbol("vec3_normalize", "builtin", "Vec3", False, "builtin", 0, 0, ["Vec3"]),
            Symbol("quat_identity", "builtin", "Quat", False, "builtin", 0, 0, []),
            Symbol("mat4_identity", "builtin", "Mat4", False, "builtin", 0, 0, []),
            Symbol("lerp", "builtin", "Float64", False, "builtin", 0, 0, ["Float64", "Float64", "Float64"]),
            Symbol("clamp", "builtin", "Float64", False, "builtin", 0, 0, ["Float64", "Float64", "Float64"]),
            Symbol("deg_to_rad", "builtin", "Float64", False, "builtin", 0, 0, ["Float64"]),
            Symbol("rad_to_deg", "builtin", "Float64", False, "builtin", 0, 0, ["Float64"]),
            Symbol("sqrt", "builtin", "Float64", False, "builtin", 0, 0, ["Float64"]),
            Symbol("sin", "builtin", "Float64", False, "builtin", 0, 0, ["Float64"]),
            Symbol("cos", "builtin", "Float64", False, "builtin", 0, 0, ["Float64"]),
            # Generation 1 ECS (Entity-Component-System) Built-ins
            Symbol("ecs_spawn", "builtin", "Entity", False, "builtin", 0, 0, ["World", "String", "Float64", "Float64", "Float64"]),
            Symbol("ecs_add_component", "builtin", "Entity", False, "builtin", 0, 0, ["World", "Entity", "String", "Any"]),
            Symbol("ecs_set_velocity", "builtin", "Entity", False, "builtin", 0, 0, ["World", "Entity", "Float64", "Float64", "Float64"]),
            Symbol("ecs_query_count", "builtin", "Int", False, "builtin", 0, 0, ["World", "String"]),
            Symbol("ecs_get_position", "builtin", "Vec3", False, "builtin", 0, 0, ["World", "Entity"]),
            # Generation 1 Scene Graph Built-ins
            Symbol("scene_create", "builtin", "Scene", False, "builtin", 0, 0, ["String"]),
            Symbol("scene_add_node", "builtin", "Int", False, "builtin", 0, 0, ["Scene", "String", "String", "Float64", "Float64", "Float64"]),
            Symbol("scene_node_count", "builtin", "Int", False, "builtin", 0, 0, ["Scene"]),
            Symbol("scene_export_gltf_summary", "builtin", "String", False, "builtin", 0, 0, ["Scene"]),
            # Generation 1 Fixed-Step Deterministic Simulation Built-ins
            Symbol("sim_step", "builtin", "Int", False, "builtin", 0, 0, ["World", "Float64"]),
            Symbol("sim_run_frames", "builtin", "Int", False, "builtin", 0, 0, ["World", "Int", "Float64"]),
            Symbol("sim_checksum", "builtin", "Int", False, "builtin", 0, 0, ["World"]),
            # Generation 1 AGI System & World-Agent-NPC Integration Built-ins
            Symbol("world_bind_agent", "builtin", "Bool", False, "builtin", 0, 0, ["World", "Agent"]),
            Symbol("world_register_npc", "builtin", "Entity", False, "builtin", 0, 0, ["World", "NPC", "Float64", "Float64", "Float64"]),
            Symbol("reason_decompose_goal", "builtin", "List[String]", False, "builtin", 0, 0, ["Agent", "String"]),
            Symbol("reason_evaluate_plan", "builtin", "Float64", False, "builtin", 0, 0, ["Agent", "List[String]"]),
            Symbol("reason_reflect", "builtin", "String", False, "builtin", 0, 0, ["Agent", "String"]),
            Symbol("memory_store", "builtin", "Int", False, "builtin", 0, 0, ["Agent", "String", "String", "String"]),
            Symbol("memory_recall", "builtin", "String", False, "builtin", 0, 0, ["Agent", "String"]),
            Symbol("memory_search", "builtin", "List[String]", False, "builtin", 0, 0, ["Agent", "String"]),
            Symbol("agent_execute_tool", "builtin", "String", False, "builtin", 0, 0, ["Agent", "String", "String"]),
            Symbol("npc_perceive_and_act", "builtin", "String", False, "builtin", 0, 0, ["NPC", "World", "String"]),
            Symbol("ai_generate_game_blueprint", "builtin", "String", False, "builtin", 0, 0, ["String"]),
            # Built-in Engine Types
            Symbol("Vec2", "builtin", "Vec2", False, "builtin", 0, 0, ["Float64", "Float64"], {"x": "Float64", "y": "Float64"}),
            Symbol("Vec3", "builtin", "Vec3", False, "builtin", 0, 0, ["Float64", "Float64", "Float64"], {"x": "Float64", "y": "Float64", "z": "Float64"}),
            Symbol("Quat", "builtin", "Quat", False, "builtin", 0, 0, [], {"x": "Float64", "y": "Float64", "z": "Float64", "w": "Float64"}),
            Symbol("Mat4", "builtin", "Mat4", False, "builtin", 0, 0, [], {"rows": "Int", "cols": "Int"}),
            Symbol("Entity", "builtin", "Entity", False, "builtin", 0, 0, [], {"id": "Int", "name": "String", "x": "Float64", "y": "Float64", "z": "Float64", "vx": "Float64", "vy": "Float64", "vz": "Float64"}),
            Symbol("Scene", "builtin", "Scene", False, "builtin", 0, 0, [], {"name": "String", "node_count": "Int"}),
            Symbol("World", "builtin", "World", False, "builtin", 0, 0, [], {"name": "String", "kind": "String", "terrain": "String", "weather": "String", "physics": "String", "ai_controller": "String", "tick_count": "Int", "sim_time": "Float64", "entity_count": "Int", "checksum": "Int", "status": "String"}),
            Symbol("Agent", "builtin", "Agent", False, "builtin", 0, 0, [], {"name": "String", "kind": "String", "model": "String", "memory": "String", "goal": "String", "autonomy": "String", "observe": "String", "control": "String", "capabilities": "List[String]", "memory_count": "Int", "plan_steps": "Int", "audit_count": "Int", "status": "String"}),
            Symbol("NPC", "builtin", "NPC", False, "builtin", 0, 0, [], {"name": "String", "kind": "String", "intelligence": "String", "memory": "String", "behavior": "String", "perception": "List[String]", "state": "String", "last_action": "String", "x": "Float64", "y": "Float64", "z": "Float64"}),
        ]
        for b in builtins:
            self.global_scope.define(b)

    def analyze(self, program: Program) -> List[Symbol]:
        for stmt in program.statements:
            self._check_stmt(stmt)
        return self.recorded_symbols

    def _push_scope(self, name: str) -> None:
        self.current_scope = SymbolTable(name, parent=self.current_scope)

    def _pop_scope(self) -> None:
        if self.current_scope.parent is not None:
            self.current_scope = self.current_scope.parent

    def _check_stmt(self, node: ASTNode) -> None:
        if isinstance(node, TypeDecl):
            self._check_type_decl(node)
        elif isinstance(node, EngineDecl):
            self._check_engine_decl(node)
        elif isinstance(node, FnDecl):
            self._check_fn_decl(node)
        elif isinstance(node, VarDecl):
            self._check_var_decl(node)
        elif isinstance(node, AssignStmt):
            self._check_assign_stmt(node)
        elif isinstance(node, IfStmt):
            self._check_if_stmt(node)
        elif isinstance(node, ForStmt):
            self._check_for_stmt(node)
        elif isinstance(node, WhileStmt):
            self._check_while_stmt(node)
        elif isinstance(node, ReturnStmt):
            self._check_return_stmt(node)
        elif isinstance(node, ExprStmt):
            self._infer_expr(node.expression)

    def _check_engine_decl(self, node: EngineDecl) -> None:
        if self.current_scope.resolve_local(node.name):
            raise self._error(f"Duplicate {node.decl_kind} declaration '{node.name}'", node)

        type_map = {"world": "World", "agent": "Agent", "npc": "NPC"}
        static_type = type_map.get(node.decl_kind, "Any")
        base_type_sym = self.global_scope.resolve(static_type)
        field_map: Dict[str, str] = dict(base_type_sym.fields) if base_type_sym else {}

        forbidden_unrestricted = {"unrestricted", "unrestricted_os", "root", "kernel", "bypass_sandbox"}

        for prop in node.properties:
            prop_type = self._infer_expr(prop.value)
            field_map[prop.name] = normalize_type(prop_type)
            if node.decl_kind == "agent" and prop.name in ("control", "autonomy"):
                if isinstance(prop.value, LiteralExpr) and str(prop.value.value).lower() in forbidden_unrestricted:
                    raise SemanticError(
                        f"AGI Permission Boundary Violation: agent '{node.name}' cannot request '{prop.name}: {prop.value.value}'; "
                        "allowed scopes are 'permitted_entities', 'supervised', 'sandboxed', or 'read_only'",
                        line=prop.line,
                        column=prop.column,
                        source_line=self._source_line(prop.line),
                        filename=self.filename,
                    )

        sym = Symbol(
            name=node.name,
            kind=node.decl_kind,
            type_name=static_type,
            mutable=True,
            scope_name=self.current_scope.scope_name,
            line=node.line,
            column=node.column,
            fields=field_map,
        )
        self.current_scope.define(sym)
        self.recorded_symbols.append(sym)


    def _check_type_decl(self, node: TypeDecl) -> None:
        if self.current_scope.resolve_local(node.name):
            raise self._error(f"Duplicate type declaration '{node.name}'", node)
        field_map: Dict[str, str] = {}
        for f in node.fields:
            if f.name in field_map:
                raise SemanticError(
                    f"Duplicate field '{f.name}' in type '{node.name}'",
                    line=f.line,
                    column=f.column,
                    source_line=self._source_line(f.line),
                    filename=self.filename,
                )
            field_map[f.name] = normalize_type(f.type_annotation)

        sym = Symbol(
            name=node.name,
            kind="type",
            type_name=node.name,
            mutable=False,
            scope_name=self.current_scope.scope_name,
            line=node.line,
            column=node.column,
            param_types=list(field_map.values()),
            fields=field_map,
        )
        self.current_scope.define(sym)
        self.recorded_symbols.append(sym)

    def _check_fn_decl(self, node: FnDecl) -> None:
        if self.current_scope.resolve_local(node.name):
            raise self._error(f"Function '{node.name}' is already defined in this scope", node)

        ret_type = normalize_type(node.return_type)
        param_types = [normalize_type(p.type_annotation) for p in node.params]
        fn_sym = Symbol(
            name=node.name,
            kind="function",
            type_name=ret_type,
            mutable=False,
            scope_name=self.current_scope.scope_name,
            line=node.line,
            column=node.column,
            param_types=param_types,
        )
        self.current_scope.define(fn_sym)
        self.recorded_symbols.append(fn_sym)

        prev_return = self.current_function_return
        prev_has_return = self.current_function_has_return
        self.current_function_return = ret_type
        self.current_function_has_return = False
        self._push_scope(f"fn:{node.name}")

        for p in node.params:
            p_sym = Symbol(
                name=p.name,
                kind="parameter",
                type_name=normalize_type(p.type_annotation),
                mutable=False,
                scope_name=self.current_scope.scope_name,
                line=p.line,
                column=p.column,
            )
            self.current_scope.define(p_sym)
            self.recorded_symbols.append(p_sym)

        for stmt in node.body:
            self._check_stmt(stmt)

        if ret_type != "Void" and not self.current_function_has_return:
            self._pop_scope()
            self.current_function_return = prev_return
            self.current_function_has_return = prev_has_return
            raise self._error(
                f"Function '{node.name}' declares return type '{ret_type}' but has no 'return' statement",
                node,
            )

        self._pop_scope()
        self.current_function_return = prev_return
        self.current_function_has_return = prev_has_return

    def _check_var_decl(self, node: VarDecl) -> None:
        if self.current_scope.resolve_local(node.name):
            raise self._error(
                f"Variable '{node.name}' is already declared in scope '{self.current_scope.scope_name}'",
                node,
            )

        inferred_type = self._infer_expr(node.initializer)
        if node.type_annotation is not None:
            declared_type = normalize_type(node.type_annotation)
            if not is_type_compatible(declared_type, inferred_type):
                raise self._error(
                    f"Type mismatch in declaration of '{node.name}': expected '{declared_type}', got '{inferred_type}'",
                    node,
                )
            final_type = declared_type
        else:
            final_type = inferred_type

        sym = Symbol(
            name=node.name,
            kind="variable",
            type_name=final_type,
            mutable=node.mutable,
            scope_name=self.current_scope.scope_name,
            line=node.line,
            column=node.column,
        )
        self.current_scope.define(sym)
        self.recorded_symbols.append(sym)

    def _check_assign_stmt(self, node: AssignStmt) -> None:
        rhs_type = self._infer_expr(node.value)
        if isinstance(node.target, IdentifierExpr):
            sym = self.current_scope.resolve(node.target.name)
            if sym is None:
                raise self._error(f"Undefined variable '{node.target.name}'", node.target)
            if not sym.mutable:
                raise self._error(
                    f"Cannot assign to immutable binding '{node.target.name}' declared with 'let' (use 'mut' for mutable variables)",
                    node,
                )
            if not is_type_compatible(sym.type_name, rhs_type):
                raise self._error(
                    f"Cannot assign value of type '{rhs_type}' to variable '{node.target.name}' of type '{sym.type_name}'",
                    node,
                )
        else:
            root = node.target
            while isinstance(root, (MemberExpr, IndexExpr)):
                root = root.object_expr
            if isinstance(root, IdentifierExpr):
                root_sym = self.current_scope.resolve(root.name)
                if root_sym is None:
                    raise self._error(f"Undefined variable '{root.name}'", root)
                if not root_sym.mutable:
                    raise self._error(
                        f"Cannot mutate field or index of immutable binding '{root.name}' declared with 'let'",
                        node,
                    )
            target_type = self._infer_expr(node.target)
            if not is_type_compatible(target_type, rhs_type):
                raise self._error(
                    f"Cannot assign value of type '{rhs_type}' to target of type '{target_type}'",
                    node,
                )

    def _check_if_stmt(self, node: IfStmt) -> None:
        for branch in node.branches:
            cond_type = self._infer_expr(branch.condition)
            if cond_type not in ("Bool", "Any"):
                raise self._error(
                    f"Condition in 'if' statement must have type 'Bool', got '{cond_type}'",
                    branch.condition,
                )
            self._push_scope("if")
            for stmt in branch.body:
                self._check_stmt(stmt)
            self._pop_scope()

        if node.else_body is not None:
            self._push_scope("else")
            for stmt in node.else_body:
                self._check_stmt(stmt)
            self._pop_scope()

    def _check_for_stmt(self, node: ForStmt) -> None:
        iter_type = self._infer_expr(node.iterable)
        elem_type = "Int"
        if iter_type.startswith("List[") and iter_type.endswith("]"):
            elem_type = iter_type[5:-1]
        elif iter_type == "Tensor":
            elem_type = "Float64"
        elif iter_type != "Any":
            raise self._error(f"Expression of type '{iter_type}' is not iterable in 'for' loop", node.iterable)

        self._push_scope("for")
        loop_sym = Symbol(
            name=node.iterator_name,
            kind="variable",
            type_name=elem_type,
            mutable=False,
            scope_name=self.current_scope.scope_name,
            line=node.line,
            column=node.column,
        )
        self.current_scope.define(loop_sym)
        self.recorded_symbols.append(loop_sym)

        for stmt in node.body:
            self._check_stmt(stmt)
        self._pop_scope()

    def _check_while_stmt(self, node: WhileStmt) -> None:
        cond_type = self._infer_expr(node.condition)
        if cond_type not in ("Bool", "Any"):
            raise self._error(f"Condition in 'while' loop must have type 'Bool', got '{cond_type}'", node.condition)
        self._push_scope("while")
        for stmt in node.body:
            self._check_stmt(stmt)
        self._pop_scope()

    def _check_return_stmt(self, node: ReturnStmt) -> None:
        if self.current_function_return is None:
            raise self._error("'return' statement cannot appear outside a function", node)

        self.current_function_has_return = True
        actual_type = "Void" if node.value is None else self._infer_expr(node.value)
        if not is_type_compatible(self.current_function_return, actual_type):
            raise self._error(
                f"Return type mismatch: function expects '{self.current_function_return}', but 'return' provides '{actual_type}'",
                node,
            )

    def _infer_expr(self, expr: ASTNode) -> str:
        if isinstance(expr, LiteralExpr):
            return normalize_type(expr.literal_type)

        if isinstance(expr, IdentifierExpr):
            sym = self.current_scope.resolve(expr.name)
            if sym is None:
                raise self._error(f"Undefined identifier '{expr.name}'", expr)
            return sym.type_name

        if isinstance(expr, ListExpr):
            if not expr.elements:
                return "List[Any]"
            first_type = self._infer_expr(expr.elements[0])
            for elem in expr.elements[1:]:
                et = self._infer_expr(elem)
                if not is_type_compatible(first_type, et):
                    raise self._error(
                        f"Inconsistent element types in list literal: '{first_type}' and '{et}'",
                        elem,
                    )
            return f"List[{first_type}]"

        if isinstance(expr, TensorExpr):
            self._infer_expr(expr.data_expr)
            return "Tensor"

        if isinstance(expr, UnaryExpr):
            op_type = self._infer_expr(expr.operand)
            if expr.operator == "not":
                if op_type not in ("Bool", "Any"):
                    raise self._error(f"Logical 'not' requires 'Bool' operand, got '{op_type}'", expr)
                return "Bool"
            if op_type in NUMERIC_TYPES or op_type in ("Tensor", "Any"):
                return op_type
            raise self._error(f"Unary operator '{expr.operator}' cannot be applied to '{op_type}'", expr)

        if isinstance(expr, BinaryExpr):
            left_t = self._infer_expr(expr.left)
            right_t = self._infer_expr(expr.right)
            op = expr.operator

            if op in ("and", "or"):
                if left_t not in ("Bool", "Any") or right_t not in ("Bool", "Any"):
                    raise self._error(
                        f"Logical operator '{op}' requires 'Bool' operands, got '{left_t}' and '{right_t}'",
                        expr,
                    )
                return "Bool"

            if op in ("==", "!="):
                if not (is_type_compatible(left_t, right_t) or is_type_compatible(right_t, left_t)):
                    raise self._error(
                        f"Cannot compare incompatible types '{left_t}' and '{right_t}' with '{op}'",
                        expr,
                    )
                return "Bool"

            if op in ("<", "<=", ">", ">="):
                if left_t in NUMERIC_TYPES and right_t in NUMERIC_TYPES:
                    return "Bool"
                if "Any" in (left_t, right_t):
                    return "Bool"
                raise self._error(
                    f"Relational operator '{op}' requires numeric operands, got '{left_t}' and '{right_t}'",
                    expr,
                )

            if op == "+":
                if left_t == "String" and right_t == "String":
                    return "String"
                if "String" in (left_t, right_t) and left_t != right_t:
                    raise self._error(
                        f"Cannot concatenate '{left_t}' and '{right_t}' directly; use str(...) for explicit conversion",
                        expr,
                    )

            if op in ("+", "-", "*", "/", "%", "**", "@"):
                if left_t == "Tensor" or right_t == "Tensor":
                    return "Tensor"
                if left_t in INTEGER_TYPES and right_t in INTEGER_TYPES:
                    return "Int"
                if left_t in NUMERIC_TYPES and right_t in NUMERIC_TYPES:
                    return "Float64"
                if "Any" in (left_t, right_t):
                    return "Any"
                raise self._error(
                    f"Invalid operand types for '{op}': '{left_t}' and '{right_t}'",
                    expr,
                )

            return "Any"

        if isinstance(expr, CallExpr):
            if isinstance(expr.callee, IdentifierExpr):
                fn_sym = self.current_scope.resolve(expr.callee.name)
                if fn_sym is None:
                    raise self._error(f"Undefined function or type '{expr.callee.name}'", expr.callee)

                if fn_sym.kind == "builtin":
                    for arg in expr.args:
                        self._infer_expr(arg.value)
                    return fn_sym.type_name

                if fn_sym.kind in ("function", "type"):
                    if len(expr.args) != len(fn_sym.param_types):
                        raise self._error(
                            f"'{fn_sym.name}' expects {len(fn_sym.param_types)} argument(s), got {len(expr.args)}",
                            expr,
                        )
                    for idx, (arg, expected_t) in enumerate(zip(expr.args, fn_sym.param_types)):
                        actual_t = self._infer_expr(arg.value)
                        if not is_type_compatible(expected_t, actual_t):
                            raise self._error(
                                f"Argument {idx + 1} of '{fn_sym.name}' expects type '{expected_t}', got '{actual_t}'",
                                arg.value,
                            )
                    return fn_sym.type_name

            for arg in expr.args:
                self._infer_expr(arg.value)
            return "Any"

        if isinstance(expr, MemberExpr):
            if isinstance(expr.object_expr, IdentifierExpr):
                inst_sym = self.current_scope.resolve(expr.object_expr.name)
                if inst_sym and inst_sym.fields and expr.property_name in inst_sym.fields:
                    return inst_sym.fields[expr.property_name]
            obj_type = self._infer_expr(expr.object_expr)
            type_sym = self.current_scope.resolve(obj_type)
            if type_sym and (type_sym.kind == "type" or type_sym.fields):
                if expr.property_name not in type_sym.fields:
                    raise self._error(
                        f"Type '{obj_type}' has no field named '{expr.property_name}'",
                        expr,
                    )
                return type_sym.fields[expr.property_name]
            if obj_type == "Tensor" and expr.property_name in ("shape", "size", "ndim"):
                return "List[Int]" if expr.property_name == "shape" else "Int"
            return "Any"


        if isinstance(expr, IndexExpr):
            obj_type = self._infer_expr(expr.object_expr)
            idx_type = self._infer_expr(expr.index_expr)
            if idx_type not in INTEGER_TYPES and idx_type != "Any":
                raise self._error(f"List/Tensor index must be 'Int', got '{idx_type}'", expr.index_expr)
            if obj_type.startswith("List[") and obj_type.endswith("]"):
                return obj_type[5:-1]
            if obj_type == "Tensor":
                return "Float64"
            return "Any"

        return "Any"
