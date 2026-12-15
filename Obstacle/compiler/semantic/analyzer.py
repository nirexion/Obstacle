"""Semantic analyzer, lexical symbol table, and static type checker for OBSTACLE."""

from dataclasses import dataclass, field
import difflib
from typing import Dict, List, Optional
from compiler.diagnostics.errors import SemanticError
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
from compiler.semantic.borrow_checker import BorrowChecker

INTEGER_TYPES = {
    "Int",
    "Int8",
    "Int16",
    "Int32",
    "Int64",
    "UInt8",
    "UInt16",
    "UInt32",
    "UInt64",
    "Byte",
}
FLOAT_TYPES = {"Float", "Float16", "Float32", "Float64"}
NUMERIC_TYPES = INTEGER_TYPES | FLOAT_TYPES


def normalize_type(type_name: str) -> str:
    if not type_name:
        return "Any"
    t = type_name.strip()
    if "<" in t and t.endswith(">"):
        head, rest = t.split("<", 1)
        inner = rest[:-1]
        parts = [normalize_type(p.strip()) for p in inner.split(",")]
        return f"{normalize_type(head)}[{', '.join(parts)}]"
    if "[" in t and t.endswith("]"):
        head, rest = t.split("[", 1)
        inner = rest[:-1]
        parts = [normalize_type(p.strip()) for p in inner.split(",")]
        return f"{normalize_type(head)}[{', '.join(parts)}]"
    aliases = {
        "Float": "Float64",
        "Text": "String",
        "Unit": "Void",
        "Optional": "Option",
    }
    return aliases.get(t, t)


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
    if exp == "List[Any]" and act.startswith("List"):
        return True
    if exp.startswith("List[") and exp.endswith("]") and act.startswith("List[") and act.endswith("]"):
        return is_type_compatible(exp[5:-1], act[5:-1])
    for generic_root in ("Result", "Option", "Map", "Task", "Channel"):
        if (exp == generic_root or exp.startswith(f"{generic_root}[")) and (
            act == generic_root or act.startswith(f"{generic_root}[")
        ):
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
    param_names: List[str] = field(default_factory=list)
    min_args: Optional[int] = None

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

    def all_visible_names(self) -> List[str]:
        names = list(self.symbols.keys())
        if self.parent is not None:
            names.extend(self.parent.all_visible_names())
        return names


class SemanticAnalyzer:
    def __init__(self, source: str = "", filename: str = "<input>") -> None:
        self.source_lines = source.replace("\r\n", "\n").split("\n") if source else []
        self.filename = filename
        self.builtin_scope = SymbolTable("builtin")
        self.global_scope = SymbolTable("global", parent=self.builtin_scope)
        self.current_scope = self.global_scope
        self.recorded_symbols: List[Symbol] = []
        self.current_function_return: Optional[str] = None
        self.current_function_return_explicit: bool = True
        self.current_function_inferred_return: Optional[str] = None
        self.current_function_has_return: bool = False
        self.loop_depth: int = 0
        self._register_builtins()

    def _source_line(self, line_num: int) -> Optional[str]:
        if 1 <= line_num <= len(self.source_lines):
            return self.source_lines[line_num - 1]
        return None

    def _error(
        self,
        message: str,
        node: ASTNode,
        code: str = "E201",
        suggestion: Optional[str] = None,
    ) -> SemanticError:
        return SemanticError(
            message=message,
            line=node.line,
            column=node.column,
            source_line=self._source_line(node.line),
            filename=self.filename,
            code=code,
            suggestion=suggestion,
        )

    def _suggest_name(self, name: str) -> Optional[str]:
        candidates = self.current_scope.all_visible_names()
        matches = difflib.get_close_matches(name, candidates, n=1, cutoff=0.6)
        if matches:
            return f"Did you mean '{matches[0]}'?"
        return f"Declare '{name}' with 'store {name} = ...' or 'change {name} = ...' before using it."

    def _register_builtins(self) -> None:
        builtins = [
            # Core & Beginner-Friendly Built-ins
            Symbol("print", "builtin", "Void", False, "builtin", 0, 0, ["Any"]),
            Symbol("show", "builtin", "Void", False, "builtin", 0, 0, ["Any"]),
            Symbol("range", "builtin", "List[Int]", False, "builtin", 0, 0, ["Int"]),
            Symbol("len", "builtin", "Int", False, "builtin", 0, 0, ["Any"]),
            Symbol("str", "builtin", "String", False, "builtin", 0, 0, ["Any"]),
            Symbol("int", "builtin", "Int", False, "builtin", 0, 0, ["Any"]),
            Symbol("float", "builtin", "Float64", False, "builtin", 0, 0, ["Any"]),
            Symbol("bool", "builtin", "Bool", False, "builtin", 0, 0, ["Any"]),
            Symbol("abs", "builtin", "Float64", False, "builtin", 0, 0, ["Any"]),
            Symbol("sum", "builtin", "Float64", False, "builtin", 0, 0, ["Any"]),
            Symbol("min", "builtin", "Float64", False, "builtin", 0, 0, ["Any"]),
            Symbol("max", "builtin", "Float64", False, "builtin", 0, 0, ["Any"]),
            Symbol("typeof", "builtin", "String", False, "builtin", 0, 0, ["Any"]),
            Symbol("assert_eq", "builtin", "Bool", False, "builtin", 0, 0, ["Any", "Any"]),
            Symbol("assert_true", "builtin", "Bool", False, "builtin", 0, 0, ["Bool"]),
            # Result & Option Constructors and Helpers
            Symbol("Ok", "builtin", "Result", False, "builtin", 0, 0, ["Any"]),
            Symbol("Err", "builtin", "Result", False, "builtin", 0, 0, ["Any"]),
            Symbol("Some", "builtin", "Option", False, "builtin", 0, 0, ["Any"]),
            Symbol("None", "variable", "Option", False, "builtin", 0, 0, []),
            Symbol("is_ok", "builtin", "Bool", False, "builtin", 0, 0, ["Result"]),
            Symbol("is_err", "builtin", "Bool", False, "builtin", 0, 0, ["Result"]),
            Symbol("is_some", "builtin", "Bool", False, "builtin", 0, 0, ["Option"]),
            Symbol("is_none", "builtin", "Bool", False, "builtin", 0, 0, ["Option"]),
            Symbol("unwrap", "builtin", "Any", False, "builtin", 0, 0, ["Any"]),
            Symbol("unwrap_or", "builtin", "Any", False, "builtin", 0, 0, ["Any", "Any"]),
            # Standard Text Processing Built-ins
            Symbol("text_upper", "builtin", "String", False, "builtin", 0, 0, ["String"]),
            Symbol("text_lower", "builtin", "String", False, "builtin", 0, 0, ["String"]),
            Symbol("text_trim", "builtin", "String", False, "builtin", 0, 0, ["String"]),
            Symbol("text_split", "builtin", "List[String]", False, "builtin", 0, 0, ["String", "String"]),
            Symbol("text_join", "builtin", "String", False, "builtin", 0, 0, ["String", "List[Any]"]),
            Symbol("text_replace", "builtin", "String", False, "builtin", 0, 0, ["String", "String", "String"]),
            Symbol("text_contains", "builtin", "Bool", False, "builtin", 0, 0, ["String", "String"]),
            Symbol("text_starts_with", "builtin", "Bool", False, "builtin", 0, 0, ["String", "String"]),
            Symbol("text_ends_with", "builtin", "Bool", False, "builtin", 0, 0, ["String", "String"]),
            Symbol("text_slice", "builtin", "String", False, "builtin", 0, 0, ["String", "Int", "Int"]),
            Symbol("text_repeat", "builtin", "String", False, "builtin", 0, 0, ["String", "Int"]),
            # Standard Collections (List & Map) Built-ins
            Symbol("list_push", "builtin", "List[Any]", False, "builtin", 0, 0, ["List[Any]", "Any"]),
            Symbol("list_pop", "builtin", "Any", False, "builtin", 0, 0, ["List[Any]"]),
            Symbol("list_reverse", "builtin", "List[Any]", False, "builtin", 0, 0, ["List[Any]"]),
            Symbol("list_sort", "builtin", "List[Any]", False, "builtin", 0, 0, ["List[Any]"]),
            Symbol("list_contains", "builtin", "Bool", False, "builtin", 0, 0, ["List[Any]", "Any"]),
            Symbol("list_slice", "builtin", "List[Any]", False, "builtin", 0, 0, ["List[Any]", "Int", "Int"]),
            Symbol("map_new", "builtin", "Map", False, "builtin", 0, 0, []),
            Symbol("map_set", "builtin", "Map", False, "builtin", 0, 0, ["Map", "String", "Any"]),
            Symbol("map_get", "builtin", "Any", False, "builtin", 0, 0, ["Map", "String"]),
            Symbol("map_has", "builtin", "Bool", False, "builtin", 0, 0, ["Map", "String"]),
            Symbol("map_remove", "builtin", "Bool", False, "builtin", 0, 0, ["Map", "String"]),
            Symbol("map_keys", "builtin", "List[String]", False, "builtin", 0, 0, ["Map"]),
            Symbol("map_values", "builtin", "List[Any]", False, "builtin", 0, 0, ["Map"]),
            Symbol("map_len", "builtin", "Int", False, "builtin", 0, 0, ["Map"]),
            # Standard JSON & File I/O Built-ins
            Symbol("json_stringify", "builtin", "String", False, "builtin", 0, 0, ["Any"]),
            Symbol("json_parse", "builtin", "Any", False, "builtin", 0, 0, ["String"]),
            Symbol("io_read_text", "builtin", "String", False, "builtin", 0, 0, ["String"]),
            Symbol("io_write_text", "builtin", "Bool", False, "builtin", 0, 0, ["String", "String"]),
            Symbol("io_append_text", "builtin", "Bool", False, "builtin", 0, 0, ["String", "String"]),
            Symbol("io_file_exists", "builtin", "Bool", False, "builtin", 0, 0, ["String"]),
            Symbol("io_delete_file", "builtin", "Bool", False, "builtin", 0, 0, ["String"]),
            # Generation 3 Structured Concurrency & Channel Built-ins
            Symbol("channel_new", "builtin", "Channel", False, "builtin", 0, 0, []),
            Symbol("channel_send", "builtin", "Bool", False, "builtin", 0, 0, ["Channel", "Any"]),
            Symbol("channel_recv", "builtin", "Any", False, "builtin", 0, 0, ["Channel"]),
            Symbol("channel_len", "builtin", "Int", False, "builtin", 0, 0, ["Channel"]),
            Symbol("task_await", "builtin", "Any", False, "builtin", 0, 0, ["Task"]),
            Symbol("sleep_ms", "builtin", "Void", False, "builtin", 0, 0, ["Int"]),
            # Extended Math Built-ins
            Symbol("floor", "builtin", "Int", False, "builtin", 0, 0, ["Float64"]),
            Symbol("ceil", "builtin", "Int", False, "builtin", 0, 0, ["Float64"]),
            Symbol("round", "builtin", "Int", False, "builtin", 0, 0, ["Float64"]),
            Symbol("pow", "builtin", "Float64", False, "builtin", 0, 0, ["Float64", "Float64"]),
            Symbol("log", "builtin", "Float64", False, "builtin", 0, 0, ["Float64"]),
            Symbol("pi", "builtin", "Float64", False, "builtin", 0, 0, []),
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
            # Built-in Standard & Engine Types
            Symbol("Error", "builtin", "Error", False, "builtin", 0, 0, ["String"], {"message": "String", "line": "Int", "column": "Int"}),
            Symbol("Result", "builtin", "Result", False, "builtin", 0, 0, [], {"ok": "Bool", "value": "Any", "error": "String"}),
            Symbol("Option", "builtin", "Option", False, "builtin", 0, 0, [], {"has_value": "Bool", "value": "Any"}),
            Symbol("Vec2", "builtin", "Vec2", False, "builtin", 0, 0, ["Float64", "Float64"], {"x": "Float64", "y": "Float64"}),
            Symbol("Vec3", "builtin", "Vec3", False, "builtin", 0, 0, ["Float64", "Float64", "Float64"], {"x": "Float64", "y": "Float64", "z": "Float64"}),
            Symbol("Quat", "builtin", "Quat", False, "builtin", 0, 0, [], {"x": "Float64", "y": "Float64", "z": "Float64", "w": "Float64"}),
            Symbol("Mat4", "builtin", "Mat4", False, "builtin", 0, 0, [], {"rows": "Int", "cols": "Int"}),
            Symbol("Entity", "builtin", "Entity", False, "builtin", 0, 0, [], {"id": "Int", "name": "String", "x": "Float64", "y": "Float64", "z": "Float64", "vx": "Float64", "vy": "Float64", "vz": "Float64"}),
            Symbol("Scene", "builtin", "Scene", False, "builtin", 0, 0, [], {"name": "String", "node_count": "Int"}),
            Symbol("World", "builtin", "World", False, "builtin", 0, 0, [], {"name": "String", "kind": "String", "terrain": "String", "weather": "String", "physics": "String", "ai_controller": "String", "tick_count": "Int", "sim_time": "Float64", "entity_count": "Int", "checksum": "Int", "status": "String"}),
            Symbol("Agent", "builtin", "Agent", False, "builtin", 0, 0, [], {"name": "String", "kind": "String", "model": "String", "memory": "String", "goal": "String", "autonomy": "String", "observe": "String", "control": "String", "capabilities": "List[String]", "memory_count": "Int", "plan_steps": "Int", "audit_count": "Int", "status": "String"}),
            Symbol("NPC", "builtin", "NPC", False, "builtin", 0, 0, [], {"name": "String", "kind": "String", "intelligence": "String", "memory": "String", "behavior": "String", "perception": "List[String]", "state": "String", "last_action": "String", "x": "Float64", "y": "Float64", "z": "Float64"}),
            Symbol("Task", "builtin", "Task", False, "builtin", 0, 0, [], {"done": "Bool"}),
            Symbol("Channel", "builtin", "Channel", False, "builtin", 0, 0, [], {"len": "Int"}),
        ]
        for b in builtins:
            self.builtin_scope.define(b)

    def analyze(self, program: Program) -> List[Symbol]:
        for stmt in program.statements:
            self._check_stmt(stmt)
        BorrowChecker(
            source="\n".join(self.source_lines),
            filename=self.filename,
        ).check(program)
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
        elif isinstance(node, LoopStmt):
            self._check_loop_stmt(node)
        elif isinstance(node, BreakStmt):
            if self.loop_depth <= 0:
                raise self._error(
                    "'break' can only be used inside a 'for', 'while', or 'loop' block",
                    node,
                    code="E207",
                    suggestion="Move 'break' inside a loop, or use 'return' to exit a function.",
                )
        elif isinstance(node, ContinueStmt):
            if self.loop_depth <= 0:
                raise self._error(
                    "'continue' can only be used inside a 'for', 'while', or 'loop' block",
                    node,
                    code="E207",
                    suggestion="Move 'continue' inside a loop body.",
                )
        elif isinstance(node, MatchStmt):
            self._check_match_stmt(node)
        elif isinstance(node, AttemptStmt):
            self._check_attempt_stmt(node)
        elif isinstance(node, RaiseStmt):
            self._infer_expr(node.message_expr)
        elif isinstance(node, ReturnStmt):
            self._check_return_stmt(node)
        elif isinstance(node, ReleaseStmt):
            self._infer_expr(node.target)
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
            param_names=list(field_map.keys()),
            fields=field_map,
        )
        self.current_scope.define(sym)
        self.recorded_symbols.append(sym)

    def _check_fn_decl(self, node: FnDecl) -> None:
        if self.current_scope.resolve_local(node.name):
            raise self._error(f"Function '{node.name}' is already defined in this scope", node)

        ret_type = normalize_type(node.return_type) if node.return_type_explicit else "Any"
        param_types: List[str] = []
        param_names: List[str] = []
        min_args = 0
        seen_default = False
        for p in node.params:
            p_type = normalize_type(p.type_annotation)
            if p.default_value is not None:
                def_t = self._infer_expr(p.default_value)
                if p_type == "Any":
                    p_type = def_t
                elif not is_type_compatible(p_type, def_t):
                    raise self._error(
                        f"Default value for parameter '{p.name}' has type '{def_t}', expected '{p_type}'",
                        p.default_value,
                        code="E205",
                    )
                seen_default = True
            else:
                if seen_default:
                    raise self._error(
                        f"Required parameter '{p.name}' cannot follow a parameter with a default value",
                        node,
                        code="E206",
                        suggestion="Place parameters with default values at the end of the parameter list.",
                    )
                min_args += 1
            param_types.append(p_type)
            param_names.append(p.name)

        fn_sym = Symbol(
            name=node.name,
            kind="function",
            type_name=ret_type,
            mutable=False,
            scope_name=self.current_scope.scope_name,
            line=node.line,
            column=node.column,
            param_types=param_types,
            param_names=param_names,
            min_args=min_args,
        )
        self.current_scope.define(fn_sym)
        self.recorded_symbols.append(fn_sym)

        prev_return = self.current_function_return
        prev_explicit = self.current_function_return_explicit
        prev_inferred = self.current_function_inferred_return
        prev_has_return = self.current_function_has_return

        self.current_function_return = ret_type
        self.current_function_return_explicit = node.return_type_explicit
        self.current_function_inferred_return = None
        self.current_function_has_return = False
        self._push_scope(f"fn:{node.name}")

        for p, p_type in zip(node.params, param_types):
            p_sym = Symbol(
                name=p.name,
                kind="parameter",
                type_name=p_type,
                mutable=False,
                scope_name=self.current_scope.scope_name,
                line=p.line,
                column=p.column,
            )
            self.current_scope.define(p_sym)
            self.recorded_symbols.append(p_sym)

        for stmt in node.body:
            self._check_stmt(stmt)

        if node.return_type_explicit and ret_type != "Void" and not self.current_function_has_return:
            self._pop_scope()
            self.current_function_return = prev_return
            self.current_function_return_explicit = prev_explicit
            self.current_function_inferred_return = prev_inferred
            self.current_function_has_return = prev_has_return
            raise self._error(
                f"Function '{node.name}' declares return type '{ret_type}' but has no 'return' statement",
                node,
                code="E205",
                suggestion=f"Add a 'return <value>' statement returning '{ret_type}', or remove '-> {ret_type}'.",
            )

        if not node.return_type_explicit:
            fn_sym.type_name = self.current_function_inferred_return or "Void"

        self._pop_scope()
        self.current_function_return = prev_return
        self.current_function_return_explicit = prev_explicit
        self.current_function_inferred_return = prev_inferred
        self.current_function_has_return = prev_has_return

    def _check_var_decl(self, node: VarDecl) -> None:
        # In OBSTACLE v1.0, `change name = expr` without a type annotation updates an existing variable if present.
        if node.is_change and node.type_annotation is None:
            existing = self.current_scope.resolve(node.name)
            if existing is not None and existing.kind in ("variable", "parameter"):
                inferred_type = self._infer_expr(node.initializer)
                if not existing.mutable:
                    raise self._error(
                        f"Cannot assign to immutable binding '{node.name}' declared with 'store'/'let'/'seal'",
                        node,
                        code="E202",
                        suggestion=f"Declare '{node.name}' with 'change' (or 'mut') if it needs to be updated.",
                    )
                if not is_type_compatible(existing.type_name, inferred_type):
                    raise self._error(
                        f"Cannot assign value of type '{inferred_type}' to variable '{node.name}' of type '{existing.type_name}'",
                        node,
                        code="E205",
                        suggestion=f"Ensure the new value matches '{existing.type_name}' or cast explicitly with 'as {existing.type_name}'.",
                    )
                node.is_reassignment = True
                return

        if self.current_scope.resolve_local(node.name):
            raise self._error(
                f"Variable '{node.name}' is already declared in scope '{self.current_scope.scope_name}'",
                node,
                code="E201",
                suggestion=f"Use '{node.name} = ...' or 'change {node.name} = ...' to update a mutable variable, or pick a new name.",
            )

        inferred_type = self._infer_expr(node.initializer)
        if node.type_annotation is not None:
            declared_type = normalize_type(node.type_annotation)
            if not is_type_compatible(declared_type, inferred_type):
                raise self._error(
                    f"Type mismatch in declaration of '{node.name}': expected '{declared_type}', got '{inferred_type}'",
                    node,
                    code="E205",
                    suggestion=f"Change the value to type '{declared_type}' or omit ': {node.type_annotation}' to use type inference.",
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
                raise self._error(
                    f"Undefined variable '{node.target.name}'",
                    node.target,
                    code="E203",
                    suggestion=self._suggest_name(node.target.name),
                )
            if not sym.mutable:
                raise self._error(
                    f"Cannot assign to immutable binding '{node.target.name}' declared with 'let' (use 'mut' or 'change' for mutable variables)",
                    node,
                    code="E202",
                    suggestion=f"Change the declaration of '{node.target.name}' to use 'change' or 'mut'.",
                )
            if not is_type_compatible(sym.type_name, rhs_type):
                raise self._error(
                    f"Cannot assign value of type '{rhs_type}' to variable '{node.target.name}' of type '{sym.type_name}'",
                    node,
                    code="E205",
                )
        else:
            root = node.target
            while isinstance(root, (MemberExpr, IndexExpr)):
                root = root.object_expr
            if isinstance(root, IdentifierExpr):
                root_sym = self.current_scope.resolve(root.name)
                if root_sym is None:
                    raise self._error(
                        f"Undefined variable '{root.name}'",
                        root,
                        code="E203",
                        suggestion=self._suggest_name(root.name),
                    )
                if not root_sym.mutable:
                    raise self._error(
                        f"Cannot mutate field or index of immutable binding '{root.name}' declared with 'let'",
                        node,
                        code="E202",
                        suggestion=f"Declare '{root.name}' with 'change' or 'mut' before mutating its fields or items.",
                    )
            target_type = self._infer_expr(node.target)
            if not is_type_compatible(target_type, rhs_type):
                raise self._error(
                    f"Cannot assign value of type '{rhs_type}' to target of type '{target_type}'",
                    node,
                    code="E205",
                )

    def _check_if_stmt(self, node: IfStmt) -> None:
        for branch in node.branches:
            cond_type = self._infer_expr(branch.condition)
            if cond_type not in ("Bool", "Any"):
                raise self._error(
                    f"Condition in 'if'/'when' statement must have type 'Bool', got '{cond_type}'",
                    branch.condition,
                    code="E205",
                    suggestion="Use a comparison such as 'x > 0', 'name == \"Ada\"', or a Bool value.",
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
        elif iter_type == "Range":
            elem_type = "Int"
        elif iter_type == "String":
            elem_type = "String"
        elif iter_type == "Tensor":
            elem_type = "Float64"
        elif iter_type != "Any":
            raise self._error(
                f"Expression of type '{iter_type}' is not iterable in 'for' loop",
                node.iterable,
                code="E205",
                suggestion="Iterate over a List, a Range like '1..=10', or 'range(n)'.",
            )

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

        self.loop_depth += 1
        try:
            for stmt in node.body:
                self._check_stmt(stmt)
        finally:
            self.loop_depth -= 1
        self._pop_scope()

    def _check_while_stmt(self, node: WhileStmt) -> None:
        cond_type = self._infer_expr(node.condition)
        if cond_type not in ("Bool", "Any"):
            raise self._error(
                f"Condition in 'while' loop must have type 'Bool', got '{cond_type}'",
                node.condition,
                code="E205",
            )
        self._push_scope("while")
        self.loop_depth += 1
        try:
            for stmt in node.body:
                self._check_stmt(stmt)
        finally:
            self.loop_depth -= 1
        self._pop_scope()

    def _check_loop_stmt(self, node: LoopStmt) -> None:
        if node.count_expr is not None:
            cnt_t = self._infer_expr(node.count_expr)
            if cnt_t not in INTEGER_TYPES and cnt_t != "Any":
                raise self._error(
                    f"Count in 'loop <count>:' must be an integer, got '{cnt_t}'",
                    node.count_expr,
                    code="E205",
                    suggestion="Pass an integer count such as 'loop 5:' or omit the count for an open 'loop:'.",
                )
        self._push_scope("loop")
        self.loop_depth += 1
        try:
            for stmt in node.body:
                self._check_stmt(stmt)
        finally:
            self.loop_depth -= 1
        self._pop_scope()

    def _check_match_stmt(self, node: MatchStmt) -> None:
        subject_t = self._infer_expr(node.subject)
        for arm in node.arms:
            if arm.pattern is not None:
                pat_t = self._infer_expr(arm.pattern)
                if not (is_type_compatible(subject_t, pat_t) or is_type_compatible(pat_t, subject_t)):
                    raise self._error(
                        f"Match pattern of type '{pat_t}' cannot match subject of type '{subject_t}'",
                        arm.pattern,
                        code="E205",
                    )
            self._push_scope("match_arm")
            for stmt in arm.body:
                self._check_stmt(stmt)
            self._pop_scope()

    def _check_attempt_stmt(self, node: AttemptStmt) -> None:
        self._push_scope("attempt")
        for stmt in node.try_body:
            self._check_stmt(stmt)
        self._pop_scope()

        if node.rescue_body is not None:
            self._push_scope("rescue")
            if node.rescue_var:
                err_sym = Symbol(
                    name=node.rescue_var,
                    kind="variable",
                    type_name="Error",
                    mutable=False,
                    scope_name=self.current_scope.scope_name,
                    line=node.line,
                    column=node.column,
                    fields={"message": "String", "line": "Int", "column": "Int"},
                )
                self.current_scope.define(err_sym)
                self.recorded_symbols.append(err_sym)
            for stmt in node.rescue_body:
                self._check_stmt(stmt)
            self._pop_scope()

        if node.ensure_body is not None:
            self._push_scope("ensure")
            for stmt in node.ensure_body:
                self._check_stmt(stmt)
            self._pop_scope()

    def _check_return_stmt(self, node: ReturnStmt) -> None:
        if self.current_function_return is None:
            raise self._error("'return' statement cannot appear outside a function", node)

        self.current_function_has_return = True
        actual_type = "Void" if node.value is None else self._infer_expr(node.value)
        if not self.current_function_return_explicit:
            if self.current_function_inferred_return is None:
                self.current_function_inferred_return = actual_type
            elif not is_type_compatible(self.current_function_inferred_return, actual_type):
                self.current_function_inferred_return = "Any"
            return

        if not is_type_compatible(self.current_function_return, actual_type):
            raise self._error(
                f"Return type mismatch: function expects '{self.current_function_return}', but 'return' provides '{actual_type}'",
                node,
                code="E205",
            )

    def _infer_expr(self, expr: ASTNode) -> str:
        if isinstance(expr, LiteralExpr):
            return normalize_type(expr.literal_type)

        if isinstance(expr, IdentifierExpr):
            sym = self.current_scope.resolve(expr.name)
            if sym is None:
                raise self._error(
                    f"Undefined identifier '{expr.name}'",
                    expr,
                    code="E203",
                    suggestion=self._suggest_name(expr.name),
                )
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
                        code="E205",
                        suggestion="Keep all items in a single list the same type.",
                    )
            return f"List[{first_type}]"

        if isinstance(expr, TensorExpr):
            self._infer_expr(expr.data_expr)
            return "Tensor"

        if isinstance(expr, RangeExpr):
            start_t = self._infer_expr(expr.start)
            end_t = self._infer_expr(expr.end)
            if start_t not in INTEGER_TYPES and start_t != "Any":
                raise self._error(
                    f"Range start must be an integer, got '{start_t}'",
                    expr.start,
                    code="E205",
                )
            if end_t not in INTEGER_TYPES and end_t != "Any":
                raise self._error(
                    f"Range end must be an integer, got '{end_t}'",
                    expr.end,
                    code="E205",
                )
            return "List[Int]"

        if isinstance(expr, CastExpr):
            self._infer_expr(expr.expr)
            return normalize_type(expr.target_type)

        if isinstance(expr, TryPropagateExpr):
            inner_t = self._infer_expr(expr.expr)
            if inner_t.startswith("Result[") and inner_t.endswith("]"):
                ok_part = inner_t[7:-1].split(",", 1)[0].strip()
                return normalize_type(ok_part)
            if inner_t.startswith("Option[") and inner_t.endswith("]"):
                return normalize_type(inner_t[7:-1].strip())
            return "Any"

        if isinstance(expr, OwnershipExpr):
            return self._infer_expr(expr.operand)

        if isinstance(expr, SpawnExpr):
            inner_t = self._infer_expr(expr.expr)
            if inner_t == "Any":
                return "Task"
            return f"Task[{inner_t}]"

        if isinstance(expr, AwaitExpr):
            inner_t = self._infer_expr(expr.expr)
            if inner_t.startswith("Task[") and inner_t.endswith("]"):
                return normalize_type(inner_t[5:-1].strip())
            if inner_t == "Task":
                return "Any"
            return inner_t

        if isinstance(expr, UnaryExpr):
            op_type = self._infer_expr(expr.operand)
            if expr.operator == "not":
                if op_type not in ("Bool", "Any"):
                    raise self._error(f"Logical 'not' requires 'Bool' operand, got '{op_type}'", expr, code="E205")
                return "Bool"
            if op_type in NUMERIC_TYPES or op_type in ("Tensor", "Any"):
                return op_type
            raise self._error(f"Unary operator '{expr.operator}' cannot be applied to '{op_type}'", expr, code="E205")

        if isinstance(expr, BinaryExpr):
            left_t = self._infer_expr(expr.left)
            right_t = self._infer_expr(expr.right)
            op = expr.operator

            if op in ("and", "or"):
                if left_t not in ("Bool", "Any") or right_t not in ("Bool", "Any"):
                    raise self._error(
                        f"Logical operator '{op}' requires 'Bool' operands, got '{left_t}' and '{right_t}'",
                        expr,
                        code="E205",
                    )
                return "Bool"

            if op in ("==", "!="):
                if not (is_type_compatible(left_t, right_t) or is_type_compatible(right_t, left_t)):
                    raise self._error(
                        f"Cannot compare incompatible types '{left_t}' and '{right_t}' with '{op}'",
                        expr,
                        code="E205",
                    )
                return "Bool"

            if op in ("<", "<=", ">", ">="):
                if left_t in NUMERIC_TYPES and right_t in NUMERIC_TYPES:
                    return "Bool"
                if left_t == "String" and right_t == "String":
                    return "Bool"
                if "Any" in (left_t, right_t):
                    return "Bool"
                raise self._error(
                    f"Relational operator '{op}' requires numeric operands, got '{left_t}' and '{right_t}'",
                    expr,
                    code="E205",
                )

            if op == "+":
                if left_t == "String" and right_t == "String":
                    return "String"
                if "String" in (left_t, right_t) and left_t != right_t and "Any" not in (left_t, right_t):
                    raise self._error(
                        f"Cannot concatenate '{left_t}' and '{right_t}' directly; use str(...) for explicit conversion",
                        expr,
                        code="E204",
                        suggestion='Wrap non-text values with str(...), for example: "Total: " + str(count)',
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
                    code="E205",
                )

            return "Any"

        if isinstance(expr, CallExpr):
            if isinstance(expr.callee, IdentifierExpr):
                fn_sym = self.current_scope.resolve(expr.callee.name)
                if fn_sym is None:
                    raise self._error(
                        f"Undefined function or type '{expr.callee.name}'",
                        expr.callee,
                        code="E203",
                        suggestion=self._suggest_name(expr.callee.name),
                    )

                if fn_sym.kind == "builtin":
                    for arg in expr.args:
                        self._infer_expr(arg.value)
                    return fn_sym.type_name

                if fn_sym.kind in ("function", "type"):
                    min_req = fn_sym.min_args if fn_sym.min_args is not None else len(fn_sym.param_types)
                    max_allowed = len(fn_sym.param_types)
                    if not (min_req <= len(expr.args) <= max_allowed):
                        expected_desc = (
                            f"{min_req}"
                            if min_req == max_allowed
                            else f"{min_req} to {max_allowed}"
                        )
                        raise self._error(
                            f"'{fn_sym.name}' expects {expected_desc} argument(s), got {len(expr.args)}",
                            expr,
                            code="E206",
                        )

                    param_type_by_name = (
                        dict(zip(fn_sym.param_names, fn_sym.param_types))
                        if fn_sym.param_names
                        else fn_sym.fields
                    )
                    for idx, arg in enumerate(expr.args):
                        actual_t = self._infer_expr(arg.value)
                        if arg.name is not None and param_type_by_name:
                            if arg.name not in param_type_by_name:
                                raise self._error(
                                    f"Unknown named argument '{arg.name}' for '{fn_sym.name}'",
                                    arg.value,
                                    code="E206",
                                )
                            expected_t = param_type_by_name[arg.name]
                        else:
                            expected_t = fn_sym.param_types[idx]
                        if not is_type_compatible(expected_t, actual_t):
                            raise self._error(
                                f"Argument {idx + 1} of '{fn_sym.name}' expects type '{expected_t}', got '{actual_t}'",
                                arg.value,
                                code="E205",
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
            base_obj_type = obj_type.split("[", 1)[0]
            type_sym = self.current_scope.resolve(obj_type) or self.current_scope.resolve(base_obj_type)
            if type_sym and (type_sym.kind == "type" or type_sym.fields):
                if expr.property_name not in type_sym.fields:
                    raise self._error(
                        f"Type '{obj_type}' has no field named '{expr.property_name}'",
                        expr,
                        code="E203",
                    )
                return type_sym.fields[expr.property_name]
            if obj_type == "Tensor" and expr.property_name in ("shape", "size", "ndim"):
                return "List[Int]" if expr.property_name == "shape" else "Int"
            return "Any"

        if isinstance(expr, IndexExpr):
            obj_type = self._infer_expr(expr.object_expr)
            idx_type = self._infer_expr(expr.index_expr)
            if obj_type.startswith("Map") or obj_type == "Map":
                return "Any"
            if idx_type not in INTEGER_TYPES and idx_type != "Any":
                raise self._error(
                    f"List/Tensor index must be 'Int', got '{idx_type}'",
                    expr.index_expr,
                    code="E205",
                )
            if obj_type.startswith("List[") and obj_type.endswith("]"):
                return obj_type[5:-1]
            if obj_type == "String":
                return "String"
            if obj_type == "Tensor":
                return "Float64"
            return "Any"

        return "Any"
