"""OBSTACLE Runtime Environment, Tensor Engine prototype, and OBIR Virtual Machine Interpreter."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from compiler.diagnostics.errors import ObstacleRuntimeError
from compiler.ir.obir import OBIRGenerator, OBIRInstruction, OBIRModule
from compiler.parser.ast_nodes import Program
from runtime.engine import EngineRuntimeState, execute_engine_builtin


@dataclass
class ObstacleStructInstance:
    type_name: str
    fields: Dict[str, Any]

    def __repr__(self) -> str:
        pairs = ", ".join(
            f"{k}: {format_obstacle_value(v)}"
            for k, v in self.fields.items()
            if not k.startswith("_")
        )
        return f"{self.type_name}({pairs})"



class ObstacleTensor:
    """First-class Tensor value in the OBSTACLE Runtime & Intelligence engine."""

    def __init__(self, data: Any) -> None:
        if isinstance(data, ObstacleTensor):
            self.data = list(data.data)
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


class LexicalScope:
    def __init__(self, parent: Optional["LexicalScope"] = None) -> None:
        self.parent = parent
        self.values: Dict[str, Any] = {}
        self.mutability: Dict[str, bool] = {}

    def define(self, name: str, value: Any, mutable: bool = False) -> None:
        self.values[name] = value
        self.mutability[name] = mutable

    def get(self, name: str, inst: OBIRInstruction, filename: str, source_line: Optional[str]) -> Any:
        if name in self.values:
            return self.values[name]
        if self.parent is not None:
            return self.parent.get(name, inst, filename, source_line)
        clean = name.lstrip("%")
        raise ObstacleRuntimeError(
            f"Undefined identifier '{clean}'",
            line=inst.line,
            column=inst.column,
            source_line=source_line,
            filename=filename,
        )

    def assign(
        self,
        name: str,
        value: Any,
        inst: OBIRInstruction,
        filename: str,
        source_line: Optional[str],
    ) -> None:
        if name in self.values:
            if not self.mutability.get(name, False):
                clean = name.lstrip("%")
                raise ObstacleRuntimeError(
                    f"Cannot reassign immutable variable '{clean}' declared with 'let'",
                    line=inst.line,
                    column=inst.column,
                    source_line=source_line,
                    filename=filename,
                )
            self.values[name] = value
            return
        if self.parent is not None:
            self.parent.assign(name, value, inst, filename, source_line)
            return
        clean = name.lstrip("%")
        raise ObstacleRuntimeError(
            f"Undefined variable '{clean}' in assignment",
            line=inst.line,
            column=inst.column,
            source_line=source_line,
            filename=filename,
        )


@dataclass
class ExecutionResult:
    stdout: List[str] = field(default_factory=list)
    return_value: Any = None
    globals_snapshot: Dict[str, str] = field(default_factory=dict)
    step_count: int = 0
    executed_ir: bool = True
    engine_state: Optional[Dict[str, Any]] = None

    @property
    def output_text(self) -> str:
        return "\n".join(self.stdout)

    def to_dict(self) -> dict:
        data = {
            "stdout": self.stdout,
            "output_text": self.output_text,
            "return_value": format_obstacle_value(self.return_value),
            "globals": self.globals_snapshot,
            "step_count": self.step_count,
            "executed_ir": self.executed_ir,
        }
        if self.engine_state is not None:
            data["engine_state"] = self.engine_state
        return data


class Interpreter:
    """
    OBSTACLE Virtual Machine Interpreter that executes generated OBIR (OBIRModule)
    instructions directly using register frames, label jump tables, and lexical scopes.
    """

    MAX_STEPS = 100_000

    def __init__(self, source: str = "", filename: str = "<input>") -> None:
        self.source_lines = source.replace("\r\n", "\n").split("\n") if source else []
        self.filename = filename
        self.global_scope = LexicalScope()
        self.stdout: List[str] = []
        self.step_count = 0
        self.module: Optional[OBIRModule] = None
        self.engine_state = EngineRuntimeState()

    def _source_line(self, line_num: int) -> Optional[str]:
        if 1 <= line_num <= len(self.source_lines):
            return self.source_lines[line_num - 1]
        return None

    def execute(self, program: Program) -> ExecutionResult:
        """Compiles AST to OBIR and executes the resulting OBIRModule."""
        obir_module = OBIRGenerator().generate(program)
        return self.execute_obir(obir_module)

    def execute_obir(self, obir_module: OBIRModule) -> ExecutionResult:
        """Executes a compiled OBIRModule instruction stream directly."""
        self.module = obir_module
        ret_val = self._run_instruction_stream(
            instructions=obir_module.entry_instructions,
            initial_scope=self.global_scope,
        )

        snapshot: Dict[str, str] = {}
        for k, v in self.global_scope.values.items():
            snapshot[k.lstrip("%")] = format_obstacle_value(v)

        eng_dict = self.engine_state.to_dict() if self.engine_state.has_active_state() else None

        return ExecutionResult(
            stdout=self.stdout,
            return_value=ret_val,
            globals_snapshot=snapshot,
            step_count=self.step_count,
            executed_ir=True,
            engine_state=eng_dict,
        )


    def _run_instruction_stream(
        self,
        instructions: List[OBIRInstruction],
        initial_scope: LexicalScope,
    ) -> Any:
        registers: Dict[str, Any] = {}
        current_scope = initial_scope

        # Precompute label jump targets
        label_table: Dict[str, int] = {}
        for idx, inst in enumerate(instructions):
            if inst.opcode == "LABEL" and inst.dest:
                label_table[inst.dest] = idx

        def read_reg(reg_name: str, inst: OBIRInstruction) -> Any:
            if reg_name in registers:
                return registers[reg_name]
            return current_scope.get(reg_name, inst, self.filename, self._source_line(inst.line))

        pc = 0
        num_inst = len(instructions)

        while pc < num_inst:
            inst = instructions[pc]
            self.step_count += 1
            if self.step_count > self.MAX_STEPS:
                raise ObstacleRuntimeError(
                    f"Execution step budget ({self.MAX_STEPS} OBIR instructions) exceeded — check for infinite recursion or loop",
                    line=inst.line,
                    column=inst.column,
                    source_line=self._source_line(inst.line),
                    filename=self.filename,
                )

            op = inst.opcode

            if op in ("LABEL", "NOOP"):
                pc += 1
                continue

            if op == "HALT" or op == "RET_VOID":
                return None

            if op == "RET":
                return read_reg(inst.operands[0], inst)

            if op == "PUSH_SCOPE":
                current_scope = LexicalScope(parent=current_scope)
                pc += 1
                continue

            if op == "POP_SCOPE":
                if current_scope.parent is not None:
                    current_scope = current_scope.parent
                pc += 1
                continue

            if op == "CONST_INT":
                registers[inst.dest] = int(inst.operands[0])
            elif op == "CONST_FLOAT":
                registers[inst.dest] = float(inst.operands[0])
            elif op == "CONST_STR":
                registers[inst.dest] = inst.operands[0]
            elif op == "CONST_BOOL":
                registers[inst.dest] = inst.operands[0].lower() == "true"
            elif op == "COPY":
                registers[inst.dest] = read_reg(inst.operands[0], inst)
            elif op == "LET_BIND":
                val = read_reg(inst.operands[0], inst)
                current_scope.define(inst.dest, val, mutable=False)
            elif op == "MUT_ALLOC":
                val = read_reg(inst.operands[0], inst)
                current_scope.define(inst.dest, val, mutable=True)
            elif op == "LOAD":
                var_name = inst.operands[0]
                registers[inst.dest] = current_scope.get(
                    var_name, inst, self.filename, self._source_line(inst.line)
                )
            elif op == "STORE":
                val = read_reg(inst.operands[0], inst)
                current_scope.assign(
                    inst.dest, val, inst, self.filename, self._source_line(inst.line)
                )
            elif op == "UNARY_OP":
                u_op = inst.operands[0]
                operand_val = read_reg(inst.operands[1], inst)
                if u_op == "not":
                    registers[inst.dest] = not bool(operand_val)
                elif u_op == "-":
                    if isinstance(operand_val, ObstacleTensor):
                        registers[inst.dest] = operand_val._elementwise(-1.0, lambda a, b: a * b)
                    else:
                        registers[inst.dest] = -operand_val
                else:
                    registers[inst.dest] = +operand_val
            elif op in (
                "ADD",
                "SUB",
                "MUL",
                "DIV",
                "MOD",
                "POW",
                "MATMUL",
                "CMP_EQ",
                "CMP_NEQ",
                "CMP_LT",
                "CMP_LTE",
                "CMP_GT",
                "CMP_GTE",
            ):
                left_val = read_reg(inst.operands[0], inst)
                right_val = read_reg(inst.operands[1], inst)
                registers[inst.dest] = self._apply_obir_binary(op, left_val, right_val, inst)
            elif op == "BRANCH_FALSE":
                cond_val = read_reg(inst.operands[0], inst)
                target_label = inst.operands[1]
                if not bool(cond_val):
                    pc = label_table[target_label]
                    continue
            elif op == "BRANCH_TRUE":
                cond_val = read_reg(inst.operands[0], inst)
                target_label = inst.operands[1]
                if bool(cond_val):
                    pc = label_table[target_label]
                    continue
            elif op == "JUMP":
                target_label = inst.operands[0]
                pc = label_table[target_label]
                continue
            elif op == "LIST_NEW":
                registers[inst.dest] = [read_reg(r, inst) for r in inst.operands]
            elif op == "TENSOR_NEW":
                raw = read_reg(inst.operands[0], inst)
                try:
                    registers[inst.dest] = ObstacleTensor(raw)
                except Exception as exc:
                    raise ObstacleRuntimeError(
                        str(exc),
                        line=inst.line,
                        column=inst.column,
                        source_line=self._source_line(inst.line),
                        filename=self.filename,
                    ) from exc
            elif op == "ITER_LEN":
                seq = read_reg(inst.operands[0], inst)
                items = seq.data if isinstance(seq, ObstacleTensor) else seq
                if not isinstance(items, list):
                    raise ObstacleRuntimeError(
                        "For-loop target is not iterable",
                        line=inst.line,
                        column=inst.column,
                        source_line=self._source_line(inst.line),
                        filename=self.filename,
                    )
                registers[inst.dest] = len(items)
            elif op == "INDEX_GET":
                obj = read_reg(inst.operands[0], inst)
                idx = read_reg(inst.operands[1], inst)
                target_list = obj.data if isinstance(obj, ObstacleTensor) else obj
                if isinstance(target_list, list) and isinstance(idx, int):
                    if 0 <= idx < len(target_list):
                        registers[inst.dest] = target_list[idx]
                    else:
                        raise ObstacleRuntimeError(
                            f"Index {idx} out of bounds for length {len(target_list)}",
                            line=inst.line,
                            column=inst.column,
                            source_line=self._source_line(inst.line),
                            filename=self.filename,
                        )
                else:
                    raise ObstacleRuntimeError(
                        "Invalid index operation",
                        line=inst.line,
                        column=inst.column,
                        source_line=self._source_line(inst.line),
                        filename=self.filename,
                    )
            elif op == "INDEX_SET":
                obj = read_reg(inst.dest, inst)
                idx = read_reg(inst.operands[0], inst)
                val = read_reg(inst.operands[1], inst)
                if isinstance(obj, list) and isinstance(idx, int):
                    if 0 <= idx < len(obj):
                        obj[idx] = val
                    else:
                        raise ObstacleRuntimeError(
                            f"Index {idx} out of bounds for assignment",
                            line=inst.line,
                            column=inst.column,
                            source_line=self._source_line(inst.line),
                            filename=self.filename,
                        )
                else:
                    raise ObstacleRuntimeError(
                        "Invalid index assignment target",
                        line=inst.line,
                        column=inst.column,
                        source_line=self._source_line(inst.line),
                        filename=self.filename,
                    )
            elif op == "GET_FIELD":
                obj = read_reg(inst.operands[0], inst)
                prop_name = inst.operands[1]
                if isinstance(obj, ObstacleStructInstance):
                    if prop_name in obj.fields:
                        registers[inst.dest] = obj.fields[prop_name]
                    else:
                        raise ObstacleRuntimeError(
                            f"Field '{prop_name}' does not exist on '{obj.type_name}'",
                            line=inst.line,
                            column=inst.column,
                            source_line=self._source_line(inst.line),
                            filename=self.filename,
                        )
                elif isinstance(obj, ObstacleTensor):
                    if prop_name == "shape":
                        registers[inst.dest] = obj.shape
                    elif prop_name == "size":
                        registers[inst.dest] = obj.size
                    elif prop_name == "ndim":
                        registers[inst.dest] = obj.ndim
                    else:
                        raise ObstacleRuntimeError(
                            f"Cannot access property '{prop_name}' on Tensor",
                            line=inst.line,
                            column=inst.column,
                            source_line=self._source_line(inst.line),
                            filename=self.filename,
                        )
                else:
                    raise ObstacleRuntimeError(
                        f"Cannot access property '{prop_name}'",
                        line=inst.line,
                        column=inst.column,
                        source_line=self._source_line(inst.line),
                        filename=self.filename,
                    )
            elif op == "SET_FIELD":
                obj = read_reg(inst.dest, inst)
                prop_name = inst.operands[0]
                val = read_reg(inst.operands[1], inst)
                if isinstance(obj, ObstacleStructInstance):
                    obj.fields[prop_name] = val
                else:
                    raise ObstacleRuntimeError(
                        "Cannot assign property on non-struct value",
                        line=inst.line,
                        column=inst.column,
                        source_line=self._source_line(inst.line),
                        filename=self.filename,
                    )
            elif op == "CALL":
                callee_name = inst.operands[0]
                raw_args = inst.operands[1:]
                arg_vals: List[Any] = []
                arg_names: List[Optional[str]] = []
                for raw_arg in raw_args:
                    if "=" in raw_arg and not raw_arg.startswith("%"):
                        k, r = raw_arg.split("=", 1)
                        arg_names.append(k)
                        arg_vals.append(read_reg(r, inst))
                    else:
                        arg_names.append(None)
                        arg_vals.append(read_reg(raw_arg, inst))

                registers[inst.dest] = self._exec_call(callee_name, arg_vals, arg_names, inst)

            pc += 1

        return None

    def _apply_obir_binary(self, opcode: str, left: Any, right: Any, inst: OBIRInstruction) -> Any:
        op_symbol_map = {
            "ADD": "+",
            "SUB": "-",
            "MUL": "*",
            "DIV": "/",
            "MOD": "%",
            "POW": "**",
            "MATMUL": "@",
            "CMP_EQ": "==",
            "CMP_NEQ": "!=",
            "CMP_LT": "<",
            "CMP_LTE": "<=",
            "CMP_GT": ">",
            "CMP_GTE": ">=",
        }
        op = op_symbol_map[opcode]
        try:
            if isinstance(left, ObstacleTensor) or isinstance(right, ObstacleTensor):
                t_left = (
                    left
                    if isinstance(left, ObstacleTensor)
                    else ObstacleTensor([left] * len(right.data))
                )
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
                return left + right
            if op == "-":
                return left - right
            if op == "*":
                return left * right
            if op == "/":
                if right == 0:
                    raise ObstacleRuntimeError(
                        "Division by zero",
                        line=inst.line,
                        column=inst.column,
                        source_line=self._source_line(inst.line),
                        filename=self.filename,
                    )
                if isinstance(left, int) and isinstance(right, int) and left % right == 0:
                    return left // right
                return left / right
            if op == "%":
                if right == 0:
                    raise ObstacleRuntimeError(
                        "Modulo by zero",
                        line=inst.line,
                        column=inst.column,
                        source_line=self._source_line(inst.line),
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
                line=inst.line,
                column=inst.column,
                source_line=self._source_line(inst.line),
                filename=self.filename,
            ) from exc

    def _exec_call(
        self,
        name: str,
        arg_vals: List[Any],
        arg_names: List[Optional[str]],
        inst: OBIRInstruction,
    ) -> Any:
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
            raise ObstacleRuntimeError(
                "range() expects 1 to 3 integer arguments",
                line=inst.line,
                column=inst.column,
                source_line=self._source_line(inst.line),
                filename=self.filename,
            )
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

        handled, engine_res = execute_engine_builtin(
            name=name,
            arg_vals=arg_vals,
            arg_names=arg_names,
            state=self.engine_state,
            struct_factory=lambda t_name, f_dict: ObstacleStructInstance(type_name=t_name, fields=f_dict),
        )
        if handled:
            return engine_res


        if self.module and name in self.module.types:
            t_def = self.module.types[name]
            fields: Dict[str, Any] = {}
            for idx, f_name in enumerate(t_def.field_names):
                if idx < len(arg_vals):
                    key = arg_names[idx] if arg_names[idx] else f_name
                    fields[key] = arg_vals[idx]
            return ObstacleStructInstance(type_name=name, fields=fields)

        if self.module and name in self.module.functions:
            fn_def = self.module.functions[name]
            if len(arg_vals) != len(fn_def.params):
                raise ObstacleRuntimeError(
                    f"Function '{name}' expected {len(fn_def.params)} arguments, got {len(arg_vals)}",
                    line=inst.line,
                    column=inst.column,
                    source_line=self._source_line(inst.line),
                    filename=self.filename,
                )
            fn_scope = LexicalScope(parent=self.global_scope)
            for p_name, val in zip(fn_def.params, arg_vals):
                fn_scope.define(f"%{p_name}", val, mutable=False)
            return self._run_instruction_stream(
                instructions=fn_def.instructions,
                initial_scope=fn_scope,
            )

        raise ObstacleRuntimeError(
            f"Undefined function '{name}'",
            line=inst.line,
            column=inst.column,
            source_line=self._source_line(inst.line),
            filename=self.filename,
        )
