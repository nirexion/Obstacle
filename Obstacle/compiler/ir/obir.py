"""OBIR (OBSTACLE Intermediate Representation) generator, serializer, and validator."""

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
from compiler.diagnostics.errors import OBIRValidationError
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

OBIR_FORMAT_VERSION = "0.1.0"
OBIR_JSON_MARKER = "; === OBIR_JSON_PAYLOAD ===\n"

# Formal OBIR Opcode Specification:
# opcode -> (dest_required, min_operands, max_operands)
OBIR_OPCODE_SPEC: Dict[str, Tuple[bool, int, Optional[int]]] = {
    "LABEL": (True, 0, 0),
    "HALT": (False, 0, 0),
    "RET_VOID": (False, 0, 0),
    "NOOP": (True, 0, 0),
    "RET": (False, 1, 1),
    "JUMP": (False, 1, 1),
    "PUSH_SCOPE": (False, 1, 1),
    "POP_SCOPE": (False, 1, 1),
    "END_FN": (False, 1, 1),
    "BRANCH_FALSE": (False, 2, 2),
    "BRANCH_TRUE": (False, 2, 2),
    "TRY_BEGIN": (False, 1, 1),
    "TRY_END": (False, 0, 0),
    "LOAD_ERR": (True, 0, 0),
    "RAISE": (False, 1, 1),
    "TRY_UNWRAP": (True, 1, 1),
    "CONST_INT": (True, 1, 1),
    "CONST_FLOAT": (True, 1, 1),
    "CONST_STR": (True, 1, 1),
    "CONST_BOOL": (True, 1, 1),
    "COPY": (True, 1, 1),
    "LET_BIND": (True, 1, 1),
    "MUT_ALLOC": (True, 1, 1),
    "LOAD": (True, 1, 1),
    "STORE": (True, 1, 1),
    "TENSOR_NEW": (True, 1, 1),
    "ITER_LEN": (True, 1, 1),
    "RANGE": (True, 3, 3),
    "CAST": (True, 2, 2),
    "UNARY_OP": (True, 2, 2),
    "ADD": (True, 2, 2),
    "SUB": (True, 2, 2),
    "MUL": (True, 2, 2),
    "DIV": (True, 2, 2),
    "MOD": (True, 2, 2),
    "POW": (True, 2, 2),
    "MATMUL": (True, 2, 2),
    "CMP_EQ": (True, 2, 2),
    "CMP_NEQ": (True, 2, 2),
    "CMP_LT": (True, 2, 2),
    "CMP_LTE": (True, 2, 2),
    "CMP_GT": (True, 2, 2),
    "CMP_GTE": (True, 2, 2),
    "GET_FIELD": (True, 2, 2),
    "SET_FIELD": (True, 2, 2),
    "INDEX_GET": (True, 2, 2),
    "INDEX_SET": (True, 2, 2),
    "LIST_NEW": (True, 0, None),
    "DEF_TYPE": (True, 1, None),
    "CALL": (True, 1, None),
    "SPAWN": (True, 1, None),
    "AWAIT": (True, 1, 1),
}


@dataclass
class OBIRInstruction:
    opcode: str
    dest: Optional[str] = None
    operands: List[str] = field(default_factory=list)
    type_tag: str = "Void"
    line: int = 1
    column: int = 1

    def format_line(self) -> str:
        ops = ", ".join(self.operands)
        if self.opcode == "LABEL":
            return f"{self.dest}:"
        if self.dest:
            return f"  {self.dest}:{self.type_tag} = {self.opcode} {ops}".rstrip()
        return f"  {self.opcode} {ops}".rstrip()

    def to_dict(self) -> dict:
        return {
            "opcode": self.opcode,
            "dest": self.dest,
            "operands": self.operands,
            "type_tag": self.type_tag,
            "line": self.line,
            "column": self.column,
            "formatted": self.format_line(),
        }

    @staticmethod
    def from_dict(data: dict, filename: str = "<obir>") -> "OBIRInstruction":
        if not isinstance(data, dict):
            raise OBIRValidationError("Instruction entry must be a JSON object", filename=filename)
        if "opcode" not in data or not isinstance(data["opcode"], str):
            raise OBIRValidationError("Instruction is missing string 'opcode' field", filename=filename)
        operands = data.get("operands", [])
        if not isinstance(operands, list) or not all(isinstance(x, str) for x in operands):
            raise OBIRValidationError(
                f"Instruction '{data['opcode']}' has malformed 'operands' (must be list of strings)",
                line=int(data.get("line", 1)),
                column=int(data.get("column", 1)),
                filename=filename,
            )
        dest = data.get("dest")
        if dest is not None and not isinstance(dest, str):
            raise OBIRValidationError(
                f"Instruction '{data['opcode']}' has non-string 'dest'",
                line=int(data.get("line", 1)),
                column=int(data.get("column", 1)),
                filename=filename,
            )
        return OBIRInstruction(
            opcode=data["opcode"],
            dest=dest,
            operands=list(operands),
            type_tag=str(data.get("type_tag", "Void")),
            line=int(data.get("line", 1)),
            column=int(data.get("column", 1)),
        )


@dataclass
class OBIRTypeDef:
    name: str
    field_names: List[str]
    field_types: List[str]
    line: int = 1
    column: int = 1

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "field_names": self.field_names,
            "field_types": self.field_types,
            "line": self.line,
            "column": self.column,
        }

    @staticmethod
    def from_dict(data: dict, filename: str = "<obir>") -> "OBIRTypeDef":
        if not isinstance(data, dict) or "name" not in data:
            raise OBIRValidationError("Malformed type definition in OBIR module", filename=filename)
        f_names = list(data.get("field_names", []))
        f_types = list(data.get("field_types", []))
        if len(f_names) != len(f_types) or len(f_names) == 0:
            raise OBIRValidationError(
                f"Type definition '{data.get('name')}' must have matching non-empty field_names and field_types",
                filename=filename,
            )
        return OBIRTypeDef(
            name=str(data["name"]),
            field_names=f_names,
            field_types=f_types,
            line=int(data.get("line", 1)),
            column=int(data.get("column", 1)),
        )


@dataclass
class OBIRFunction:
    name: str
    params: List[str]
    param_types: List[str]
    return_type: str
    instructions: List[OBIRInstruction] = field(default_factory=list)
    line: int = 1
    column: int = 1
    param_defaults: List[Optional[Dict[str, Any]]] = field(default_factory=list)

    def to_dict(self) -> dict:
        data = {
            "name": self.name,
            "params": self.params,
            "param_types": self.param_types,
            "return_type": self.return_type,
            "instructions": [i.to_dict() for i in self.instructions],
            "line": self.line,
            "column": self.column,
        }
        if any(d is not None for d in self.param_defaults):
            data["param_defaults"] = self.param_defaults
        return data

    @staticmethod
    def from_dict(data: dict, filename: str = "<obir>") -> "OBIRFunction":
        if not isinstance(data, dict) or "name" not in data:
            raise OBIRValidationError("Malformed function definition in OBIR module", filename=filename)
        params = list(data.get("params", []))
        param_types = list(data.get("param_types", []))
        if len(params) != len(param_types):
            raise OBIRValidationError(
                f"Function '{data.get('name')}' has mismatched params and param_types counts",
                filename=filename,
            )
        raw_insts = data.get("instructions")
        if not isinstance(raw_insts, list) or len(raw_insts) == 0:
            raise OBIRValidationError(
                f"Function '{data.get('name')}' must contain a non-empty instruction list",
                filename=filename,
            )
        raw_defaults = data.get("param_defaults", [])
        param_defaults = list(raw_defaults) if isinstance(raw_defaults, list) else []
        return OBIRFunction(
            name=str(data["name"]),
            params=params,
            param_types=param_types,
            return_type=str(data.get("return_type", "Void")),
            instructions=[OBIRInstruction.from_dict(i, filename=filename) for i in raw_insts],
            line=int(data.get("line", 1)),
            column=int(data.get("column", 1)),
            param_defaults=param_defaults,
        )


@dataclass
class OBIRModule:
    name: str
    types: Dict[str, OBIRTypeDef] = field(default_factory=dict)
    functions: Dict[str, OBIRFunction] = field(default_factory=dict)
    entry_instructions: List[OBIRInstruction] = field(default_factory=list)
    instructions: List[OBIRInstruction] = field(default_factory=list)
    obir_version: str = OBIR_FORMAT_VERSION

    def format_ir(self) -> str:
        header = f"; === OBIR Module: {self.name} (v{self.obir_version}) ==="
        body = "\n".join(inst.format_line() for inst in self.instructions)
        return f"{header}\n{body}"

    def to_dict(self) -> dict:
        return {
            "obir_version": self.obir_version,
            "name": self.name,
            "types": {k: v.to_dict() for k, v in self.types.items()},
            "functions": {k: v.to_dict() for k, v in self.functions.items()},
            "entry_instructions": [i.to_dict() for i in self.entry_instructions],
            "instructions": [i.to_dict() for i in self.instructions],
            "text": self.format_ir(),
        }

    def serialize(self) -> str:
        """Serializes the OBIRModule into the canonical .obir file format (disassembly + validated JSON payload)."""
        self.validate()
        payload = self.to_dict()
        return f"{payload['text']}\n\n{OBIR_JSON_MARKER}{json.dumps(payload, indent=2)}\n"

    def validate(self, filename: str = "<obir>") -> None:
        """Validates OBIR schema version, opcodes, operand arities, literal formats, and jump targets."""
        if self.obir_version != OBIR_FORMAT_VERSION:
            raise OBIRValidationError(
                f"Unsupported OBIR version '{self.obir_version}' (expected '{OBIR_FORMAT_VERSION}')",
                filename=filename,
            )
        if not self.name or not isinstance(self.name, str):
            raise OBIRValidationError("OBIRModule requires a non-empty module 'name'", filename=filename)
        if not self.entry_instructions:
            raise OBIRValidationError(
                f"OBIRModule '{self.name}' has an empty 'entry_instructions' stream",
                filename=filename,
            )

        self._validate_instruction_stream(self.entry_instructions, f"entry.{self.name}", filename)
        for fn_name, fn_def in self.functions.items():
            self._validate_instruction_stream(fn_def.instructions, f"fn.{fn_name}", filename)

    @staticmethod
    def _validate_instruction_stream(
        stream: List[OBIRInstruction],
        stream_name: str,
        filename: str,
    ) -> None:
        labels = set()
        for inst in stream:
            if inst.opcode not in OBIR_OPCODE_SPEC:
                raise OBIRValidationError(
                    f"Unknown OBIR opcode '{inst.opcode}' in {stream_name}",
                    line=inst.line,
                    column=inst.column,
                    filename=filename,
                )
            dest_req, min_ops, max_ops = OBIR_OPCODE_SPEC[inst.opcode]
            if dest_req and (inst.dest is None or inst.dest.strip() == ""):
                raise OBIRValidationError(
                    f"Opcode '{inst.opcode}' in {stream_name} requires a destination register/label",
                    line=inst.line,
                    column=inst.column,
                    filename=filename,
                )
            if not dest_req and inst.dest is not None:
                raise OBIRValidationError(
                    f"Opcode '{inst.opcode}' in {stream_name} must not specify a destination register",
                    line=inst.line,
                    column=inst.column,
                    filename=filename,
                )
            op_count = len(inst.operands)
            if op_count < min_ops or (max_ops is not None and op_count > max_ops):
                expected_str = f"{min_ops}" if min_ops == max_ops else f">={min_ops}"
                raise OBIRValidationError(
                    f"Opcode '{inst.opcode}' in {stream_name} expects {expected_str} operand(s), got {op_count}",
                    line=inst.line,
                    column=inst.column,
                    filename=filename,
                )
            if inst.opcode == "CONST_INT":
                try:
                    int(inst.operands[0])
                except ValueError as exc:
                    raise OBIRValidationError(
                        f"CONST_INT operand '{inst.operands[0]}' is not a valid integer",
                        line=inst.line,
                        column=inst.column,
                        filename=filename,
                    ) from exc
            elif inst.opcode == "CONST_FLOAT":
                try:
                    float(inst.operands[0])
                except ValueError as exc:
                    raise OBIRValidationError(
                        f"CONST_FLOAT operand '{inst.operands[0]}' is not a valid float",
                        line=inst.line,
                        column=inst.column,
                        filename=filename,
                    ) from exc
            elif inst.opcode == "CONST_BOOL":
                if inst.operands[0].lower() not in ("true", "false"):
                    raise OBIRValidationError(
                        f"CONST_BOOL operand '{inst.operands[0]}' must be 'true' or 'false'",
                        line=inst.line,
                        column=inst.column,
                        filename=filename,
                    )
            elif inst.opcode == "RANGE":
                if inst.operands[2].lower() not in ("true", "false"):
                    raise OBIRValidationError(
                        f"RANGE inclusive flag '{inst.operands[2]}' must be 'true' or 'false'",
                        line=inst.line,
                        column=inst.column,
                        filename=filename,
                    )
            if inst.opcode == "LABEL" and inst.dest:
                if inst.dest in labels:
                    raise OBIRValidationError(
                        f"Duplicate label '{inst.dest}' in {stream_name}",
                        line=inst.line,
                        column=inst.column,
                        filename=filename,
                    )
                labels.add(inst.dest)

        # Second pass: verify all jump & try target labels exist within this stream
        for inst in stream:
            if inst.opcode in ("JUMP", "TRY_BEGIN"):
                target = inst.operands[0]
                if target not in labels:
                    raise OBIRValidationError(
                        f"Unresolved {inst.opcode} label '{target}' in {stream_name}",
                        line=inst.line,
                        column=inst.column,
                        filename=filename,
                    )
            elif inst.opcode in ("BRANCH_FALSE", "BRANCH_TRUE"):
                target = inst.operands[1]
                if target not in labels:
                    raise OBIRValidationError(
                        f"Unresolved {inst.opcode} label '{target}' in {stream_name}",
                        line=inst.line,
                        column=inst.column,
                        filename=filename,
                    )

        last_op = stream[-1].opcode
        if last_op not in ("HALT", "RET", "RET_VOID", "LABEL", "RAISE"):
            raise OBIRValidationError(
                f"Instruction stream '{stream_name}' does not end with a valid terminator (HALT, RET, or RET_VOID)",
                line=stream[-1].line,
                column=stream[-1].column,
                filename=filename,
            )

    @staticmethod
    def from_dict(data: dict, filename: str = "<obir>") -> "OBIRModule":
        if not isinstance(data, dict):
            raise OBIRValidationError("OBIR payload must be a JSON object", filename=filename)

        required_keys = ("name", "entry_instructions")
        for req in required_keys:
            if req not in data:
                raise OBIRValidationError(
                    f"Malformed OBIR payload: missing required field '{req}'",
                    filename=filename,
                )

        version = str(data.get("obir_version", OBIR_FORMAT_VERSION))
        raw_types = data.get("types", {})
        raw_fns = data.get("functions", {})
        raw_entry = data.get("entry_instructions", [])
        raw_insts = data.get("instructions", raw_entry)

        if not isinstance(raw_types, dict) or not isinstance(raw_fns, dict) or not isinstance(raw_entry, list):
            raise OBIRValidationError(
                "Malformed OBIR payload structure: 'types'/'functions' must be objects and 'entry_instructions' must be a list",
                filename=filename,
            )

        mod = OBIRModule(
            name=str(data["name"]),
            types={k: OBIRTypeDef.from_dict(v, filename=filename) for k, v in raw_types.items()},
            functions={k: OBIRFunction.from_dict(v, filename=filename) for k, v in raw_fns.items()},
            entry_instructions=[
                OBIRInstruction.from_dict(i, filename=filename) for i in raw_entry
            ],
            instructions=[
                OBIRInstruction.from_dict(i, filename=filename) for i in raw_insts
            ],
            obir_version=version,
        )
        mod.validate(filename=filename)
        return mod

    @staticmethod
    def deserialize(raw_content: str, filename: str = "<obir>") -> "OBIRModule":
        """Parses and validates a serialized .obir text/JSON artifact, raising OBIRValidationError on any corruption."""
        if not raw_content or not raw_content.strip():
            raise OBIRValidationError("Empty .obir file", filename=filename)

        if OBIR_JSON_MARKER in raw_content:
            payload_str = raw_content.split(OBIR_JSON_MARKER, 1)[1]
        else:
            payload_str = raw_content

        try:
            data = json.loads(payload_str)
        except json.JSONDecodeError as exc:
            raise OBIRValidationError(
                f"Corrupted OBIR JSON payload: {exc.msg}",
                line=exc.lineno,
                column=exc.colno,
                filename=filename,
            ) from exc

        return OBIRModule.from_dict(data, filename=filename)


def _extract_const_default(node: Optional[ASTNode]) -> Optional[Dict[str, Any]]:
    if node is None:
        return None
    if isinstance(node, LiteralExpr):
        return {"kind": node.literal_type, "value": node.value}
    if isinstance(node, UnaryExpr) and node.operator == "-" and isinstance(node.operand, LiteralExpr):
        if node.operand.literal_type in ("Int", "Float64"):
            return {"kind": node.operand.literal_type, "value": -node.operand.value}
    if isinstance(node, ListExpr):
        items = [_extract_const_default(e) for e in node.elements]
        if all(i is not None for i in items):
            return {"kind": "List", "value": [i["value"] for i in items if i is not None]}
    return None


class OBIRGenerator:
    """Lowers an OBSTACLE AST into a validated, executable OBIRModule."""

    def __init__(self) -> None:
        self.temp_counter = 0
        self.label_counter = 0
        self.types: Dict[str, OBIRTypeDef] = {}
        self.functions: Dict[str, OBIRFunction] = {}
        self.entry_instructions: List[OBIRInstruction] = []
        self.active_stream: List[OBIRInstruction] = self.entry_instructions
        self._scope_depth: int = 0
        self._loop_stack: List[Tuple[str, str, int]] = []  # (continue_label, break_label, pre_loop_depth)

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
        line: int = 1,
        column: int = 1,
    ) -> OBIRInstruction:
        inst = OBIRInstruction(
            opcode=opcode,
            dest=dest,
            operands=operands or [],
            type_tag=type_tag,
            line=line,
            column=column,
        )
        self.active_stream.append(inst)
        return inst

    def _push_scope(self, name: str, line: int, column: int) -> None:
        self._scope_depth += 1
        self._emit("PUSH_SCOPE", operands=[name], line=line, column=column)

    def _pop_scope(self, name: str, line: int, column: int) -> None:
        self._scope_depth = max(0, self._scope_depth - 1)
        self._emit("POP_SCOPE", operands=[name], line=line, column=column)

    def generate(self, program: Program) -> OBIRModule:
        mod_name = program.module_decl.name if program.module_decl else "Main"
        self.active_stream = self.entry_instructions
        self._scope_depth = 0
        self._loop_stack = []
        self._emit("LABEL", dest=f"entry.{mod_name}", type_tag="Module", line=1, column=1)

        for stmt in program.statements:
            self._lower_stmt(stmt)

        self._emit("HALT", type_tag="Void", line=program.line, column=program.column)

        combined: List[OBIRInstruction] = [
            OBIRInstruction("LABEL", dest=f"module.{mod_name}", type_tag="Module", line=1, column=1)
        ]
        for t_def in self.types.values():
            field_desc = [
                f"{fname}:{ftype}"
                for fname, ftype in zip(t_def.field_names, t_def.field_types)
            ]
            combined.append(
                OBIRInstruction(
                    "DEF_TYPE",
                    dest=f"@type.{t_def.name}",
                    operands=field_desc,
                    type_tag="Type",
                    line=t_def.line,
                    column=t_def.column,
                )
            )
        for fn_def in self.functions.values():
            params_desc = [
                f"%{pname}:{ptype}"
                for pname, ptype in zip(fn_def.params, fn_def.param_types)
            ]
            combined.append(
                OBIRInstruction(
                    "LABEL",
                    dest=f"fn.{fn_def.name}({', '.join(params_desc)}) -> {fn_def.return_type}",
                    type_tag=fn_def.return_type,
                    line=fn_def.line,
                    column=fn_def.column,
                )
            )
            combined.extend(fn_def.instructions)
            combined.append(
                OBIRInstruction(
                    "END_FN",
                    operands=[fn_def.name],
                    type_tag=fn_def.return_type,
                    line=fn_def.line,
                    column=fn_def.column,
                )
            )
        combined.extend(self.entry_instructions)

        mod = OBIRModule(
            name=mod_name,
            types=self.types,
            functions=self.functions,
            entry_instructions=self.entry_instructions,
            instructions=combined,
            obir_version=OBIR_FORMAT_VERSION,
        )
        mod.validate()
        return mod

    def _lower_stmt(self, node: ASTNode) -> None:
        if isinstance(node, TypeDecl):
            self.types[node.name] = OBIRTypeDef(
                name=node.name,
                field_names=[f.name for f in node.fields],
                field_types=[f.type_annotation for f in node.fields],
                line=node.line,
                column=node.column,
            )
        elif isinstance(node, EngineDecl):
            type_map = {"world": "World", "agent": "Agent", "npc": "NPC"}
            static_type = type_map.get(node.decl_kind, "Any")
            name_reg = self._new_temp()
            self._emit(
                "CONST_STR",
                dest=name_reg,
                operands=[node.name],
                type_tag="String",
                line=node.line,
                column=node.column,
            )
            arg_regs: List[str] = [name_reg]
            for prop in node.properties:
                p_reg = self._lower_expr(prop.value)
                arg_regs.append(f"{prop.name}={p_reg}")
            inst_reg = self._new_temp()
            self._emit(
                "CALL",
                dest=inst_reg,
                operands=[f"__obs_declare_{node.decl_kind}", *arg_regs],
                type_tag=static_type,
                line=node.line,
                column=node.column,
            )
            self._emit(
                "MUT_ALLOC",
                dest=f"%{node.name}",
                operands=[inst_reg],
                type_tag=static_type,
                line=node.line,
                column=node.column,
            )
        elif isinstance(node, FnDecl):
            fn_stream: List[OBIRInstruction] = []
            prev_stream = self.active_stream
            prev_depth = self._scope_depth
            prev_loops = self._loop_stack
            self.active_stream = fn_stream
            self._scope_depth = 0
            self._loop_stack = []
            for s in node.body:
                self._lower_stmt(s)
            if not fn_stream or fn_stream[-1].opcode not in ("RET", "RET_VOID"):
                self._emit("RET_VOID", type_tag="Void", line=node.line, column=node.column)
            self.active_stream = prev_stream
            self._scope_depth = prev_depth
            self._loop_stack = prev_loops
            self.functions[node.name] = OBIRFunction(
                name=node.name,
                params=[p.name for p in node.params],
                param_types=[p.type_annotation for p in node.params],
                return_type=node.return_type,
                instructions=fn_stream,
                line=node.line,
                column=node.column,
                param_defaults=[_extract_const_default(p.default_value) for p in node.params],
            )
        elif isinstance(node, VarDecl):
            val_reg = self._lower_expr(node.initializer)
            if node.is_reassignment:
                self._emit(
                    "STORE",
                    dest=f"%{node.name}",
                    operands=[val_reg],
                    type_tag="Void",
                    line=node.line,
                    column=node.column,
                )
            else:
                var_type = node.type_annotation or "Auto"
                mode = "MUT_ALLOC" if node.mutable else "LET_BIND"
                self._emit(
                    mode,
                    dest=f"%{node.name}",
                    operands=[val_reg],
                    type_tag=var_type,
                    line=node.line,
                    column=node.column,
                )
        elif isinstance(node, AssignStmt):
            val_reg = self._lower_expr(node.value)
            if isinstance(node.target, IdentifierExpr):
                target_var = f"%{node.target.name}"
                if node.operator == "=":
                    self._emit(
                        "STORE",
                        dest=target_var,
                        operands=[val_reg],
                        type_tag="Void",
                        line=node.line,
                        column=node.column,
                    )
                else:
                    op_map = {"+=": "ADD", "-=": "SUB", "*=": "MUL", "/=": "DIV"}
                    arith_op = op_map.get(node.operator, "ADD")
                    cur_reg = self._new_temp()
                    self._emit(
                        "LOAD",
                        dest=cur_reg,
                        operands=[target_var],
                        line=node.line,
                        column=node.column,
                    )
                    updated_reg = self._new_temp()
                    self._emit(
                        arith_op,
                        dest=updated_reg,
                        operands=[cur_reg, val_reg],
                        line=node.line,
                        column=node.column,
                    )
                    self._emit(
                        "STORE",
                        dest=target_var,
                        operands=[updated_reg],
                        type_tag="Void",
                        line=node.line,
                        column=node.column,
                    )
            elif isinstance(node.target, MemberExpr):
                obj_reg = self._lower_expr(node.target.object_expr)
                if node.operator == "=":
                    final_reg = val_reg
                else:
                    op_map = {"+=": "ADD", "-=": "SUB", "*=": "MUL", "/=": "DIV"}
                    cur_reg = self._new_temp()
                    self._emit("GET_FIELD", dest=cur_reg, operands=[obj_reg, node.target.property_name], line=node.line, column=node.column)
                    final_reg = self._new_temp()
                    self._emit(op_map.get(node.operator, "ADD"), dest=final_reg, operands=[cur_reg, val_reg], line=node.line, column=node.column)
                self._emit(
                    "SET_FIELD",
                    dest=obj_reg,
                    operands=[node.target.property_name, final_reg],
                    type_tag="Void",
                    line=node.line,
                    column=node.column,
                )
            elif isinstance(node.target, IndexExpr):
                obj_reg = self._lower_expr(node.target.object_expr)
                idx_reg = self._lower_expr(node.target.index_expr)
                self._emit(
                    "INDEX_SET",
                    dest=obj_reg,
                    operands=[idx_reg, val_reg],
                    type_tag="Void",
                    line=node.line,
                    column=node.column,
                )
        elif isinstance(node, IfStmt):
            end_label = self._new_label("endif")
            for idx, branch in enumerate(node.branches):
                cond_reg = self._lower_expr(branch.condition)
                next_label = self._new_label(f"branch_{idx + 1}")
                self._emit(
                    "BRANCH_FALSE",
                    operands=[cond_reg, next_label],
                    line=branch.line,
                    column=branch.column,
                )
                self._push_scope("if", branch.line, branch.column)
                for s in branch.body:
                    self._lower_stmt(s)
                self._pop_scope("if", branch.line, branch.column)
                self._emit("JUMP", operands=[end_label], line=branch.line, column=branch.column)
                self._emit("LABEL", dest=next_label, line=branch.line, column=branch.column)
            if node.else_body:
                self._push_scope("else", node.line, node.column)
                for s in node.else_body:
                    self._lower_stmt(s)
                self._pop_scope("else", node.line, node.column)
            self._emit("LABEL", dest=end_label, line=node.line, column=node.column)
        elif isinstance(node, ForStmt):
            iter_reg = self._lower_expr(node.iterable)
            idx_reg = self._new_temp()
            len_reg = self._new_temp()
            cond_reg = self._new_temp()
            item_reg = self._new_temp()
            step_reg = self._new_temp()
            loop_start = self._new_label("for_loop")
            loop_continue = self._new_label("for_continue")
            loop_end = self._new_label("for_end")

            self._emit("CONST_INT", dest=idx_reg, operands=["0"], type_tag="Int", line=node.line, column=node.column)
            self._emit("ITER_LEN", dest=len_reg, operands=[iter_reg], type_tag="Int", line=node.line, column=node.column)
            self._emit("LABEL", dest=loop_start, line=node.line, column=node.column)
            self._emit("CMP_LT", dest=cond_reg, operands=[idx_reg, len_reg], type_tag="Bool", line=node.line, column=node.column)
            self._emit("BRANCH_FALSE", operands=[cond_reg, loop_end], line=node.line, column=node.column)
            pre_depth = self._scope_depth
            self._push_scope("for", node.line, node.column)
            self._emit("INDEX_GET", dest=item_reg, operands=[iter_reg, idx_reg], line=node.line, column=node.column)
            self._emit("LET_BIND", dest=f"%{node.iterator_name}", operands=[item_reg], type_tag="Auto", line=node.line, column=node.column)
            self._loop_stack.append((loop_continue, loop_end, pre_depth))
            for s in node.body:
                self._lower_stmt(s)
            self._loop_stack.pop()
            self._pop_scope("for", node.line, node.column)
            self._emit("LABEL", dest=loop_continue, line=node.line, column=node.column)
            self._emit("CONST_INT", dest=step_reg, operands=["1"], type_tag="Int", line=node.line, column=node.column)
            self._emit("ADD", dest=idx_reg, operands=[idx_reg, step_reg], type_tag="Int", line=node.line, column=node.column)
            self._emit("JUMP", operands=[loop_start], line=node.line, column=node.column)
            self._emit("LABEL", dest=loop_end, line=node.line, column=node.column)
        elif isinstance(node, WhileStmt):
            loop_start = self._new_label("while_start")
            loop_end = self._new_label("while_end")
            self._emit("LABEL", dest=loop_start, line=node.line, column=node.column)
            cond_reg = self._lower_expr(node.condition)
            self._emit("BRANCH_FALSE", operands=[cond_reg, loop_end], line=node.line, column=node.column)
            pre_depth = self._scope_depth
            self._push_scope("while", node.line, node.column)
            self._loop_stack.append((loop_start, loop_end, pre_depth))
            for s in node.body:
                self._lower_stmt(s)
            self._loop_stack.pop()
            self._pop_scope("while", node.line, node.column)
            self._emit("JUMP", operands=[loop_start], line=node.line, column=node.column)
            self._emit("LABEL", dest=loop_end, line=node.line, column=node.column)
        elif isinstance(node, LoopStmt):
            loop_start = self._new_label("loop_start")
            loop_end = self._new_label("loop_end")
            if node.count_expr is not None:
                count_reg = self._lower_expr(node.count_expr)
                idx_reg = self._new_temp()
                cond_reg = self._new_temp()
                step_reg = self._new_temp()
                loop_continue = self._new_label("loop_continue")
                self._emit("CONST_INT", dest=idx_reg, operands=["0"], type_tag="Int", line=node.line, column=node.column)
                self._emit("LABEL", dest=loop_start, line=node.line, column=node.column)
                self._emit("CMP_LT", dest=cond_reg, operands=[idx_reg, count_reg], type_tag="Bool", line=node.line, column=node.column)
                self._emit("BRANCH_FALSE", operands=[cond_reg, loop_end], line=node.line, column=node.column)
                pre_depth = self._scope_depth
                self._push_scope("loop", node.line, node.column)
                self._loop_stack.append((loop_continue, loop_end, pre_depth))
                for s in node.body:
                    self._lower_stmt(s)
                self._loop_stack.pop()
                self._pop_scope("loop", node.line, node.column)
                self._emit("LABEL", dest=loop_continue, line=node.line, column=node.column)
                self._emit("CONST_INT", dest=step_reg, operands=["1"], type_tag="Int", line=node.line, column=node.column)
                self._emit("ADD", dest=idx_reg, operands=[idx_reg, step_reg], type_tag="Int", line=node.line, column=node.column)
                self._emit("JUMP", operands=[loop_start], line=node.line, column=node.column)
                self._emit("LABEL", dest=loop_end, line=node.line, column=node.column)
            else:
                self._emit("LABEL", dest=loop_start, line=node.line, column=node.column)
                pre_depth = self._scope_depth
                self._push_scope("loop", node.line, node.column)
                self._loop_stack.append((loop_start, loop_end, pre_depth))
                for s in node.body:
                    self._lower_stmt(s)
                self._loop_stack.pop()
                self._pop_scope("loop", node.line, node.column)
                self._emit("JUMP", operands=[loop_start], line=node.line, column=node.column)
                self._emit("LABEL", dest=loop_end, line=node.line, column=node.column)
        elif isinstance(node, BreakStmt):
            if self._loop_stack:
                _, break_label, pre_depth = self._loop_stack[-1]
                for _ in range(self._scope_depth - pre_depth):
                    self._emit("POP_SCOPE", operands=["break"], line=node.line, column=node.column)
                self._emit("JUMP", operands=[break_label], line=node.line, column=node.column)
        elif isinstance(node, ContinueStmt):
            if self._loop_stack:
                cont_label, _, pre_depth = self._loop_stack[-1]
                for _ in range(self._scope_depth - pre_depth):
                    self._emit("POP_SCOPE", operands=["continue"], line=node.line, column=node.column)
                self._emit("JUMP", operands=[cont_label], line=node.line, column=node.column)
        elif isinstance(node, MatchStmt):
            subject_reg = self._lower_expr(node.subject)
            end_label = self._new_label("endmatch")
            for idx, arm in enumerate(node.arms):
                next_arm = self._new_label(f"match_arm_{idx + 1}")
                if arm.pattern is not None:
                    pat_reg = self._lower_expr(arm.pattern)
                    cmp_reg = self._new_temp()
                    self._emit("CMP_EQ", dest=cmp_reg, operands=[subject_reg, pat_reg], type_tag="Bool", line=arm.line, column=arm.column)
                    self._emit("BRANCH_FALSE", operands=[cmp_reg, next_arm], line=arm.line, column=arm.column)
                self._push_scope("match", arm.line, arm.column)
                for s in arm.body:
                    self._lower_stmt(s)
                self._pop_scope("match", arm.line, arm.column)
                self._emit("JUMP", operands=[end_label], line=arm.line, column=arm.column)
                self._emit("LABEL", dest=next_arm, line=arm.line, column=arm.column)
            self._emit("LABEL", dest=end_label, line=node.line, column=node.column)
        elif isinstance(node, AttemptStmt):
            if node.rescue_body is not None:
                rescue_label = self._new_label("rescue")
                after_label = self._new_label("after_attempt")
                self._emit("TRY_BEGIN", operands=[rescue_label], line=node.line, column=node.column)
                self._push_scope("attempt", node.line, node.column)
                for s in node.try_body:
                    self._lower_stmt(s)
                self._pop_scope("attempt", node.line, node.column)
                self._emit("TRY_END", line=node.line, column=node.column)
                self._emit("JUMP", operands=[after_label], line=node.line, column=node.column)

                self._emit("LABEL", dest=rescue_label, line=node.line, column=node.column)
                self._push_scope("rescue", node.line, node.column)
                if node.rescue_var:
                    err_reg = self._new_temp()
                    self._emit("LOAD_ERR", dest=err_reg, type_tag="Error", line=node.line, column=node.column)
                    self._emit("LET_BIND", dest=f"%{node.rescue_var}", operands=[err_reg], type_tag="Error", line=node.line, column=node.column)
                for s in node.rescue_body:
                    self._lower_stmt(s)
                self._pop_scope("rescue", node.line, node.column)
                self._emit("LABEL", dest=after_label, line=node.line, column=node.column)
                if node.ensure_body:
                    self._push_scope("ensure", node.line, node.column)
                    for s in node.ensure_body:
                        self._lower_stmt(s)
                    self._pop_scope("ensure", node.line, node.column)
            elif node.ensure_body is not None:
                rethrow_label = self._new_label("ensure_rethrow")
                normal_label = self._new_label("ensure_normal")
                self._emit("TRY_BEGIN", operands=[rethrow_label], line=node.line, column=node.column)
                self._push_scope("attempt", node.line, node.column)
                for s in node.try_body:
                    self._lower_stmt(s)
                self._pop_scope("attempt", node.line, node.column)
                self._emit("TRY_END", line=node.line, column=node.column)
                self._emit("JUMP", operands=[normal_label], line=node.line, column=node.column)

                self._emit("LABEL", dest=rethrow_label, line=node.line, column=node.column)
                err_reg = self._new_temp()
                self._emit("LOAD_ERR", dest=err_reg, type_tag="Error", line=node.line, column=node.column)
                self._push_scope("ensure", node.line, node.column)
                for s in node.ensure_body:
                    self._lower_stmt(s)
                self._pop_scope("ensure", node.line, node.column)
                self._emit("RAISE", operands=[err_reg], line=node.line, column=node.column)

                self._emit("LABEL", dest=normal_label, line=node.line, column=node.column)
                self._push_scope("ensure", node.line, node.column)
                for s in node.ensure_body:
                    self._lower_stmt(s)
                self._pop_scope("ensure", node.line, node.column)
        elif isinstance(node, RaiseStmt):
            msg_reg = self._lower_expr(node.message_expr)
            self._emit("RAISE", operands=[msg_reg], line=node.line, column=node.column)
        elif isinstance(node, ReturnStmt):
            if node.value is not None:
                ret_reg = self._lower_expr(node.value)
                self._emit("RET", operands=[ret_reg], line=node.line, column=node.column)
            else:
                self._emit("RET_VOID", line=node.line, column=node.column)
        elif isinstance(node, ReleaseStmt):
            self._lower_expr(node.target)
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
            if expr.literal_type == "Bool":
                val_repr = "true" if expr.value else "false"
            else:
                val_repr = str(expr.value)
            self._emit(
                opcode,
                dest=reg,
                operands=[val_repr],
                type_tag=expr.literal_type,
                line=expr.line,
                column=expr.column,
            )
            return reg

        if isinstance(expr, IdentifierExpr):
            reg = self._new_temp()
            self._emit(
                "LOAD",
                dest=reg,
                operands=[f"%{expr.name}"],
                line=expr.line,
                column=expr.column,
            )
            return reg

        if isinstance(expr, UnaryExpr):
            op_reg = self._lower_expr(expr.operand)
            reg = self._new_temp()
            self._emit(
                "UNARY_OP",
                dest=reg,
                operands=[expr.operator, op_reg],
                line=expr.line,
                column=expr.column,
            )
            return reg

        if isinstance(expr, RangeExpr):
            start_reg = self._lower_expr(expr.start)
            end_reg = self._lower_expr(expr.end)
            reg = self._new_temp()
            self._emit(
                "RANGE",
                dest=reg,
                operands=[start_reg, end_reg, "true" if expr.inclusive else "false"],
                type_tag="List[Int]",
                line=expr.line,
                column=expr.column,
            )
            return reg

        if isinstance(expr, CastExpr):
            val_reg = self._lower_expr(expr.expr)
            reg = self._new_temp()
            self._emit(
                "CAST",
                dest=reg,
                operands=[val_reg, expr.target_type],
                type_tag=expr.target_type,
                line=expr.line,
                column=expr.column,
            )
            return reg

        if isinstance(expr, TryPropagateExpr):
            val_reg = self._lower_expr(expr.expr)
            reg = self._new_temp()
            self._emit(
                "TRY_UNWRAP",
                dest=reg,
                operands=[val_reg],
                type_tag="Any",
                line=expr.line,
                column=expr.column,
            )
            return reg

        if isinstance(expr, OwnershipExpr):
            return self._lower_expr(expr.operand)

        if isinstance(expr, SpawnExpr):
            reg = self._new_temp()
            if isinstance(expr.expr, CallExpr) and isinstance(expr.expr.callee, IdentifierExpr):
                arg_regs: List[str] = []
                for a in expr.expr.args:
                    r = self._lower_expr(a.value)
                    arg_regs.append(f"{a.name}={r}" if a.name else r)
                self._emit(
                    "SPAWN",
                    dest=reg,
                    operands=[expr.expr.callee.name, *arg_regs],
                    type_tag="Task",
                    line=expr.line,
                    column=expr.column,
                )
                return reg
            val_reg = self._lower_expr(expr.expr)
            self._emit(
                "SPAWN",
                dest=reg,
                operands=["__obs_wrap_task", val_reg],
                type_tag="Task",
                line=expr.line,
                column=expr.column,
            )
            return reg

        if isinstance(expr, AwaitExpr):
            task_reg = self._lower_expr(expr.expr)
            reg = self._new_temp()
            self._emit(
                "AWAIT",
                dest=reg,
                operands=[task_reg],
                type_tag="Any",
                line=expr.line,
                column=expr.column,
            )
            return reg

        if isinstance(expr, BinaryExpr):
            if expr.operator == "and":
                res_reg = self._new_temp()
                end_label = self._new_label("and_end")
                left_reg = self._lower_expr(expr.left)
                self._emit("CONST_BOOL", dest=res_reg, operands=["false"], type_tag="Bool", line=expr.line, column=expr.column)
                self._emit("BRANCH_FALSE", operands=[left_reg, end_label], line=expr.line, column=expr.column)
                right_reg = self._lower_expr(expr.right)
                self._emit("COPY", dest=res_reg, operands=[right_reg], type_tag="Bool", line=expr.line, column=expr.column)
                self._emit("LABEL", dest=end_label, line=expr.line, column=expr.column)
                return res_reg

            if expr.operator == "or":
                res_reg = self._new_temp()
                end_label = self._new_label("or_end")
                left_reg = self._lower_expr(expr.left)
                self._emit("CONST_BOOL", dest=res_reg, operands=["true"], type_tag="Bool", line=expr.line, column=expr.column)
                self._emit("BRANCH_TRUE", operands=[left_reg, end_label], line=expr.line, column=expr.column)
                right_reg = self._lower_expr(expr.right)
                self._emit("COPY", dest=res_reg, operands=[right_reg], type_tag="Bool", line=expr.line, column=expr.column)
                self._emit("LABEL", dest=end_label, line=expr.line, column=expr.column)
                return res_reg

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
            }
            opcode = op_map.get(expr.operator, "BIN_OP")
            self._emit(
                opcode,
                dest=reg,
                operands=[left_reg, right_reg],
                line=expr.line,
                column=expr.column,
            )
            return reg

        if isinstance(expr, CallExpr):
            arg_regs: List[str] = []
            for a in expr.args:
                r = self._lower_expr(a.value)
                arg_regs.append(f"{a.name}={r}" if a.name else r)
            callee_name = (
                expr.callee.name
                if isinstance(expr.callee, IdentifierExpr)
                else self._lower_expr(expr.callee)
            )
            reg = self._new_temp()
            self._emit(
                "CALL",
                dest=reg,
                operands=[callee_name, *arg_regs],
                line=expr.line,
                column=expr.column,
            )
            return reg

        if isinstance(expr, ListExpr):
            elem_regs = [self._lower_expr(e) for e in expr.elements]
            reg = self._new_temp()
            self._emit(
                "LIST_NEW",
                dest=reg,
                operands=elem_regs,
                type_tag="List",
                line=expr.line,
                column=expr.column,
            )
            return reg

        if isinstance(expr, TensorExpr):
            data_reg = self._lower_expr(expr.data_expr)
            reg = self._new_temp()
            self._emit(
                "TENSOR_NEW",
                dest=reg,
                operands=[data_reg],
                type_tag="Tensor",
                line=expr.line,
                column=expr.column,
            )
            return reg

        if isinstance(expr, MemberExpr):
            obj_reg = self._lower_expr(expr.object_expr)
            reg = self._new_temp()
            self._emit(
                "GET_FIELD",
                dest=reg,
                operands=[obj_reg, expr.property_name],
                line=expr.line,
                column=expr.column,
            )
            return reg

        if isinstance(expr, IndexExpr):
            obj_reg = self._lower_expr(expr.object_expr)
            idx_reg = self._lower_expr(expr.index_expr)
            reg = self._new_temp()
            self._emit(
                "INDEX_GET",
                dest=reg,
                operands=[obj_reg, idx_reg],
                line=expr.line,
                column=expr.column,
            )
            return reg

        reg = self._new_temp()
        self._emit("NOOP", dest=reg, line=expr.line, column=expr.column)
        return reg
