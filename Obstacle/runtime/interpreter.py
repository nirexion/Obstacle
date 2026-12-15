"""OBSTACLE Runtime Environment, Tensor Engine prototype, and OBIR Virtual Machine Interpreter."""

from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
import json
import math
import os
from pathlib import Path
import queue
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
from compiler.diagnostics.errors import ObstacleRuntimeError
from compiler.ir.obir import OBIRGenerator, OBIRInstruction, OBIRModule
from compiler.parser.ast_nodes import Program
from runtime.engine import EngineRuntimeState, execute_engine_builtin


class ObstacleTask:
    """First-class concurrent task backed by a real worker-thread Future."""

    def __init__(self, future: Future) -> None:
        self._future = future

    @property
    def done(self) -> bool:
        return self._future.done()

    def await_result(self) -> Any:
        return self._future.result()

    def __repr__(self) -> str:
        status = "done" if self.done else "running"
        return f"Task({status})"


class ObstacleChannel:
    """Thread-safe FIFO message-passing channel for structured concurrency."""

    def __init__(self) -> None:
        self._queue: queue.Queue = queue.Queue()

    def send(self, value: Any) -> bool:
        self._queue.put(value)
        return True

    def recv(self) -> Any:
        return self._queue.get()

    def length(self) -> int:
        return self._queue.qsize()

    def __repr__(self) -> str:
        return f"Channel(len={self.length()})"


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
    if isinstance(val, dict):
        pairs = ", ".join(f"{k}: {format_obstacle_value(v)}" for k, v in val.items())
        return "{" + pairs + "}"
    if isinstance(val, ObstacleStructInstance):
        if val.type_name == "Result":
            if val.fields.get("ok"):
                return f"Ok({format_obstacle_value(val.fields.get('value'))})"
            return f"Err({format_obstacle_value(val.fields.get('error'))})"
        if val.type_name == "Option":
            if val.fields.get("has_value"):
                return f"Some({format_obstacle_value(val.fields.get('value'))})"
            return "None"
    return str(val)


def _to_json_compatible(val: Any) -> Any:
    if isinstance(val, ObstacleStructInstance):
        return {k: _to_json_compatible(v) for k, v in val.fields.items() if not k.startswith("_")}
    if isinstance(val, ObstacleTensor):
        return list(val.data)
    if isinstance(val, list):
        return [_to_json_compatible(v) for v in val]
    if isinstance(val, dict):
        return {str(k): _to_json_compatible(v) for k, v in val.items()}
    return val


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
        if name == "%None":
            return ObstacleStructInstance("Option", {"has_value": False, "value": None})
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
        self._stdout_lock = threading.Lock()
        self._executor: Optional[ThreadPoolExecutor] = None
        self.step_count = 0
        self.module: Optional[OBIRModule] = None
        self.engine_state = EngineRuntimeState()

    def _get_executor(self) -> ThreadPoolExecutor:
        if self._executor is None:
            self._executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="obs_task")
        return self._executor

    def _source_line(self, line_num: int) -> Optional[str]:
        if 1 <= line_num <= len(self.source_lines):
            return self.source_lines[line_num - 1]
        return None

    def _runtime_error(
        self,
        message: str,
        inst: OBIRInstruction,
        suggestion: Optional[str] = None,
    ) -> ObstacleRuntimeError:
        return ObstacleRuntimeError(
            message,
            line=inst.line,
            column=inst.column,
            source_line=self._source_line(inst.line),
            filename=self.filename,
            suggestion=suggestion,
        )

    def execute(self, program: Program) -> ExecutionResult:
        """Compiles AST to OBIR and executes the resulting OBIRModule."""
        obir_module = OBIRGenerator().generate(program)
        return self.execute_obir(obir_module)

    def execute_obir(self, obir_module: OBIRModule) -> ExecutionResult:
        """Executes a compiled OBIRModule instruction stream directly."""
        self.module = obir_module
        try:
            ret_val = self._run_instruction_stream(
                instructions=obir_module.entry_instructions,
                initial_scope=self.global_scope,
                current_fn_return_type=None,
            )
        finally:
            if self._executor is not None:
                self._executor.shutdown(wait=True)
                self._executor = None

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
        current_fn_return_type: Optional[str] = None,
    ) -> Any:
        registers: Dict[str, Any] = {}
        current_scope = initial_scope
        try_stack: List[Tuple[str, LexicalScope]] = []
        last_error: Optional[ObstacleStructInstance] = None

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
                raise self._runtime_error(
                    f"Execution step budget ({self.MAX_STEPS} OBIR instructions) exceeded — check for infinite recursion or loop",
                    inst,
                )

            op = inst.opcode

            try:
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

                if op == "TRY_BEGIN":
                    try_stack.append((inst.operands[0], current_scope))
                    pc += 1
                    continue

                if op == "TRY_END":
                    if try_stack:
                        try_stack.pop()
                    pc += 1
                    continue

                if op == "LOAD_ERR":
                    registers[inst.dest] = last_error or ObstacleStructInstance(
                        "Error", {"message": "", "line": inst.line, "column": inst.column}
                    )
                    pc += 1
                    continue

                if op == "RAISE":
                    raw_err = read_reg(inst.operands[0], inst)
                    if isinstance(raw_err, ObstacleStructInstance) and raw_err.type_name == "Error":
                        msg = str(raw_err.fields.get("message", "Runtime error"))
                    else:
                        msg = format_obstacle_value(raw_err)
                    raise self._runtime_error(msg, inst)

                if op == "TRY_UNWRAP":
                    val = read_reg(inst.operands[0], inst)
                    if isinstance(val, ObstacleStructInstance) and val.type_name == "Result":
                        if val.fields.get("ok"):
                            registers[inst.dest] = val.fields.get("value")
                        else:
                            if current_fn_return_type and current_fn_return_type.startswith("Result"):
                                return val
                            raise self._runtime_error(
                                str(val.fields.get("error", "Result contained an Err value")),
                                inst,
                                suggestion="Handle the Err case with 'is_err(res)' or wrap the call in an 'attempt:' / 'rescue err:' block.",
                            )
                    elif isinstance(val, ObstacleStructInstance) and val.type_name == "Option":
                        if val.fields.get("has_value"):
                            registers[inst.dest] = val.fields.get("value")
                        else:
                            if current_fn_return_type and current_fn_return_type.startswith("Option"):
                                return val
                            raise self._runtime_error(
                                "Cannot unwrap None Option value",
                                inst,
                                suggestion="Use 'unwrap_or(opt, default)' or check 'is_some(opt)' before unwrapping.",
                            )
                    else:
                        registers[inst.dest] = val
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
                elif op == "RANGE":
                    start_v = int(read_reg(inst.operands[0], inst))
                    end_v = int(read_reg(inst.operands[1], inst))
                    inclusive = inst.operands[2].lower() == "true"
                    registers[inst.dest] = list(range(start_v, end_v + 1 if inclusive else end_v))
                elif op == "CAST":
                    val = read_reg(inst.operands[0], inst)
                    target = inst.operands[1]
                    registers[inst.dest] = self._apply_cast(val, target, inst)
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
                        raise self._runtime_error(str(exc), inst) from exc
                elif op == "ITER_LEN":
                    seq = read_reg(inst.operands[0], inst)
                    items = seq.data if isinstance(seq, ObstacleTensor) else seq
                    if not isinstance(items, (list, str)):
                        raise self._runtime_error("For-loop target is not iterable", inst)
                    registers[inst.dest] = len(items)
                elif op == "INDEX_GET":
                    obj = read_reg(inst.operands[0], inst)
                    idx = read_reg(inst.operands[1], inst)
                    if isinstance(obj, dict):
                        key = str(idx)
                        if key in obj:
                            registers[inst.dest] = obj[key]
                        else:
                            raise self._runtime_error(f"Key '{key}' not found in Map", inst)
                    else:
                        target_seq = obj.data if isinstance(obj, ObstacleTensor) else obj
                        if isinstance(target_seq, (list, str)) and isinstance(idx, int):
                            if 0 <= idx < len(target_seq):
                                registers[inst.dest] = target_seq[idx]
                            else:
                                raise self._runtime_error(
                                    f"Index {idx} out of bounds for length {len(target_seq)}",
                                    inst,
                                )
                        else:
                            raise self._runtime_error("Invalid index operation", inst)
                elif op == "INDEX_SET":
                    obj = read_reg(inst.dest, inst)
                    idx = read_reg(inst.operands[0], inst)
                    val = read_reg(inst.operands[1], inst)
                    if isinstance(obj, dict):
                        obj[str(idx)] = val
                    elif isinstance(obj, list) and isinstance(idx, int):
                        if 0 <= idx < len(obj):
                            obj[idx] = val
                        else:
                            raise self._runtime_error(f"Index {idx} out of bounds for assignment", inst)
                    else:
                        raise self._runtime_error("Invalid index assignment target", inst)
                elif op == "GET_FIELD":
                    obj = read_reg(inst.operands[0], inst)
                    prop_name = inst.operands[1]
                    if isinstance(obj, ObstacleStructInstance):
                        if prop_name in obj.fields:
                            registers[inst.dest] = obj.fields[prop_name]
                        else:
                            raise self._runtime_error(
                                f"Field '{prop_name}' does not exist on '{obj.type_name}'",
                                inst,
                            )
                    elif isinstance(obj, ObstacleTensor):
                        if prop_name == "shape":
                            registers[inst.dest] = obj.shape
                        elif prop_name == "size":
                            registers[inst.dest] = obj.size
                        elif prop_name == "ndim":
                            registers[inst.dest] = obj.ndim
                        else:
                            raise self._runtime_error(f"Cannot access property '{prop_name}' on Tensor", inst)
                    elif isinstance(obj, ObstacleTask):
                        if prop_name == "done":
                            registers[inst.dest] = obj.done
                        else:
                            raise self._runtime_error(f"Cannot access property '{prop_name}' on Task", inst)
                    elif isinstance(obj, ObstacleChannel):
                        if prop_name == "len":
                            registers[inst.dest] = obj.length()
                        else:
                            raise self._runtime_error(f"Cannot access property '{prop_name}' on Channel", inst)
                    else:
                        raise self._runtime_error(f"Cannot access property '{prop_name}'", inst)
                elif op == "SET_FIELD":
                    obj = read_reg(inst.dest, inst)
                    prop_name = inst.operands[0]
                    val = read_reg(inst.operands[1], inst)
                    if isinstance(obj, ObstacleStructInstance):
                        obj.fields[prop_name] = val
                    else:
                        raise self._runtime_error("Cannot assign property on non-struct value", inst)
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
                elif op == "SPAWN":
                    callee_name = inst.operands[0]
                    raw_args = inst.operands[1:]
                    arg_vals = []
                    arg_names = []
                    for raw_arg in raw_args:
                        if "=" in raw_arg and not raw_arg.startswith("%"):
                            k, r = raw_arg.split("=", 1)
                            arg_names.append(k)
                            arg_vals.append(read_reg(r, inst))
                        else:
                            arg_names.append(None)
                            arg_vals.append(read_reg(raw_arg, inst))

                    if callee_name == "__obs_wrap_task":
                        wrapped = arg_vals[0] if arg_vals else None
                        fut = self._get_executor().submit(lambda v=wrapped: v)
                    else:
                        fut = self._get_executor().submit(
                            self._exec_call, callee_name, list(arg_vals), list(arg_names), inst
                        )
                    registers[inst.dest] = ObstacleTask(fut)
                elif op == "AWAIT":
                    task_val = read_reg(inst.operands[0], inst)
                    if isinstance(task_val, ObstacleTask):
                        registers[inst.dest] = task_val.await_result()
                    else:
                        registers[inst.dest] = task_val

                pc += 1
            except ObstacleRuntimeError as exc:
                if try_stack:
                    rescue_label, saved_scope = try_stack.pop()
                    current_scope = saved_scope
                    last_error = ObstacleStructInstance(
                        "Error",
                        {
                            "message": exc.message,
                            "line": exc.line,
                            "column": exc.column,
                        },
                    )
                    pc = label_table[rescue_label]
                    continue
                raise

        return None

    def _apply_cast(self, val: Any, target: str, inst: OBIRInstruction) -> Any:
        try:
            if target in ("Int", "Int8", "Int16", "Int32", "Int64", "UInt8", "UInt16", "UInt32", "UInt64", "Byte"):
                return int(val)
            if target in ("Float", "Float16", "Float32", "Float64"):
                return float(val)
            if target in ("String", "Text"):
                return format_obstacle_value(val)
            if target == "Bool":
                return bool(val)
            return val
        except Exception as exc:
            raise self._runtime_error(f"Cannot cast value '{format_obstacle_value(val)}' to '{target}': {exc}", inst) from exc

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
                    raise self._runtime_error(
                        "Division by zero",
                        inst,
                        suggestion="Check that the divisor is not 0 before dividing, or handle it in an 'attempt:'/'rescue:' block.",
                    )
                if isinstance(left, int) and isinstance(right, int) and left % right == 0:
                    return left // right
                return left / right
            if op == "%":
                if right == 0:
                    raise self._runtime_error("Modulo by zero", inst)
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
            raise self._runtime_error(f"Runtime error in '{op}': {exc}", inst) from exc

    def _exec_call(
        self,
        name: str,
        arg_vals: List[Any],
        arg_names: List[Optional[str]],
        inst: OBIRInstruction,
    ) -> Any:
        # --- Core & Beginner Built-ins ---
        if name in ("print", "show"):
            rendered = " ".join(format_obstacle_value(v) for v in arg_vals)
            with self._stdout_lock:
                self.stdout.append(rendered)
            return None
        if name == "range":
            if len(arg_vals) == 1:
                return list(range(int(arg_vals[0])))
            if len(arg_vals) == 2:
                return list(range(int(arg_vals[0]), int(arg_vals[1])))
            if len(arg_vals) == 3:
                return list(range(int(arg_vals[0]), int(arg_vals[1]), int(arg_vals[2])))
            raise self._runtime_error("range() expects 1 to 3 integer arguments", inst)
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
        if name == "bool":
            return bool(arg_vals[0])
        if name == "abs":
            return abs(arg_vals[0])
        if name == "sum":
            target = arg_vals[0].data if isinstance(arg_vals[0], ObstacleTensor) else arg_vals[0]
            return sum(target)
        if name == "min":
            if len(arg_vals) == 1:
                target = arg_vals[0].data if isinstance(arg_vals[0], ObstacleTensor) else arg_vals[0]
                return min(target)
            return min(arg_vals)
        if name == "max":
            if len(arg_vals) == 1:
                target = arg_vals[0].data if isinstance(arg_vals[0], ObstacleTensor) else arg_vals[0]
                return max(target)
            return max(arg_vals)
        if name == "typeof":
            v = arg_vals[0]
            if isinstance(v, bool):
                return "Bool"
            if isinstance(v, int):
                return "Int"
            if isinstance(v, float):
                return "Float64"
            if isinstance(v, str):
                return "Text"
            if isinstance(v, list):
                return "List"
            if isinstance(v, dict):
                return "Map"
            if isinstance(v, ObstacleTensor):
                return "Tensor"
            if isinstance(v, ObstacleTask):
                return "Task"
            if isinstance(v, ObstacleChannel):
                return "Channel"
            if isinstance(v, ObstacleStructInstance):
                return v.type_name
            return "Void"
        if name == "assert_eq":
            if arg_vals[0] != arg_vals[1]:
                raise self._runtime_error(
                    f"Assertion failed: expected {format_obstacle_value(arg_vals[1])}, got {format_obstacle_value(arg_vals[0])}",
                    inst,
                )
            return True
        if name == "assert_true":
            if not bool(arg_vals[0]):
                msg = str(arg_vals[1]) if len(arg_vals) > 1 else "Assertion failed: condition was false"
                raise self._runtime_error(msg, inst)
            return True

        # --- Result & Option Built-ins ---
        if name == "Ok":
            return ObstacleStructInstance("Result", {"ok": True, "value": arg_vals[0], "error": ""})
        if name == "Err":
            return ObstacleStructInstance("Result", {"ok": False, "value": None, "error": format_obstacle_value(arg_vals[0])})
        if name == "Some":
            return ObstacleStructInstance("Option", {"has_value": True, "value": arg_vals[0]})
        if name == "is_ok":
            v = arg_vals[0]
            return isinstance(v, ObstacleStructInstance) and v.type_name == "Result" and bool(v.fields.get("ok"))
        if name == "is_err":
            v = arg_vals[0]
            return isinstance(v, ObstacleStructInstance) and v.type_name == "Result" and not bool(v.fields.get("ok"))
        if name == "is_some":
            v = arg_vals[0]
            return isinstance(v, ObstacleStructInstance) and v.type_name == "Option" and bool(v.fields.get("has_value"))
        if name == "is_none":
            v = arg_vals[0]
            return isinstance(v, ObstacleStructInstance) and v.type_name == "Option" and not bool(v.fields.get("has_value"))
        if name == "unwrap":
            v = arg_vals[0]
            if isinstance(v, ObstacleStructInstance) and v.type_name == "Result":
                if v.fields.get("ok"):
                    return v.fields.get("value")
                raise self._runtime_error(f"Called unwrap() on Err: {v.fields.get('error')}", inst)
            if isinstance(v, ObstacleStructInstance) and v.type_name == "Option":
                if v.fields.get("has_value"):
                    return v.fields.get("value")
                raise self._runtime_error("Called unwrap() on None", inst)
            return v
        if name == "unwrap_or":
            v = arg_vals[0]
            default_v = arg_vals[1]
            if isinstance(v, ObstacleStructInstance) and v.type_name == "Result":
                return v.fields.get("value") if v.fields.get("ok") else default_v
            if isinstance(v, ObstacleStructInstance) and v.type_name == "Option":
                return v.fields.get("value") if v.fields.get("has_value") else default_v
            return v

        # --- Text Processing Built-ins ---
        if name == "text_upper":
            return str(arg_vals[0]).upper()
        if name == "text_lower":
            return str(arg_vals[0]).lower()
        if name == "text_trim":
            return str(arg_vals[0]).strip()
        if name == "text_split":
            sep = str(arg_vals[1]) if len(arg_vals) > 1 else " "
            return str(arg_vals[0]).split(sep) if sep else list(str(arg_vals[0]))
        if name == "text_join":
            return str(arg_vals[0]).join(format_obstacle_value(x) for x in arg_vals[1])
        if name == "text_replace":
            return str(arg_vals[0]).replace(str(arg_vals[1]), str(arg_vals[2]))
        if name == "text_contains":
            return str(arg_vals[1]) in str(arg_vals[0])
        if name == "text_starts_with":
            return str(arg_vals[0]).startswith(str(arg_vals[1]))
        if name == "text_ends_with":
            return str(arg_vals[0]).endswith(str(arg_vals[1]))
        if name == "text_slice":
            return str(arg_vals[0])[int(arg_vals[1]):int(arg_vals[2])]
        if name == "text_repeat":
            return str(arg_vals[0]) * max(0, int(arg_vals[1]))

        # --- Collections (List & Map) Built-ins ---
        if name == "list_push":
            lst = arg_vals[0]
            if not isinstance(lst, list):
                raise self._runtime_error("list_push() expects a List as its first argument", inst)
            lst.append(arg_vals[1])
            return lst
        if name == "list_pop":
            lst = arg_vals[0]
            if not isinstance(lst, list) or len(lst) == 0:
                raise self._runtime_error("list_pop() cannot pop from an empty list", inst)
            return lst.pop()
        if name == "list_reverse":
            return list(reversed(arg_vals[0]))
        if name == "list_sort":
            return sorted(arg_vals[0])
        if name == "list_contains":
            return arg_vals[1] in arg_vals[0]
        if name == "list_slice":
            return list(arg_vals[0])[int(arg_vals[1]):int(arg_vals[2])]
        if name == "map_new":
            return {}
        if name == "map_set":
            m = arg_vals[0]
            if not isinstance(m, dict):
                raise self._runtime_error("map_set() expects a Map as its first argument", inst)
            m[str(arg_vals[1])] = arg_vals[2]
            return m
        if name == "map_get":
            m = arg_vals[0]
            key = str(arg_vals[1])
            if not isinstance(m, dict):
                raise self._runtime_error("map_get() expects a Map as its first argument", inst)
            if key in m:
                return m[key]
            if len(arg_vals) > 2:
                return arg_vals[2]
            raise self._runtime_error(f"Key '{key}' not found in Map", inst)
        if name == "map_has":
            return isinstance(arg_vals[0], dict) and str(arg_vals[1]) in arg_vals[0]
        if name == "map_remove":
            m = arg_vals[0]
            key = str(arg_vals[1])
            if isinstance(m, dict) and key in m:
                del m[key]
                return True
            return False
        if name == "map_keys":
            return list(arg_vals[0].keys())
        if name == "map_values":
            return list(arg_vals[0].values())
        if name == "map_len":
            return len(arg_vals[0])

        # --- JSON & File I/O Built-ins ---
        if name == "json_stringify":
            return json.dumps(_to_json_compatible(arg_vals[0]))
        if name == "json_parse":
            try:
                return json.loads(str(arg_vals[0]))
            except json.JSONDecodeError as exc:
                raise self._runtime_error(f"Invalid JSON input: {exc.msg}", inst) from exc
        if name == "io_read_text":
            p = Path(str(arg_vals[0]))
            if not p.is_file():
                raise self._runtime_error(f"File not found: '{p}'", inst)
            return p.read_text(encoding="utf-8")
        if name == "io_write_text":
            p = Path(str(arg_vals[0]))
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(str(arg_vals[1]), encoding="utf-8")
            return True
        if name == "io_append_text":
            p = Path(str(arg_vals[0]))
            p.parent.mkdir(parents=True, exist_ok=True)
            with p.open("a", encoding="utf-8") as fh:
                fh.write(str(arg_vals[1]))
            return True
        if name == "io_file_exists":
            return os.path.exists(str(arg_vals[0]))
        if name == "io_delete_file":
            p = Path(str(arg_vals[0]))
            if p.is_file():
                p.unlink()
                return True
            return False

        # --- Structured Concurrency & Channel Built-ins ---
        if name == "channel_new":
            return ObstacleChannel()
        if name == "channel_send":
            ch = arg_vals[0]
            if not isinstance(ch, ObstacleChannel):
                raise self._runtime_error("channel_send() expects a Channel as its first argument", inst)
            return ch.send(arg_vals[1])
        if name == "channel_recv":
            ch = arg_vals[0]
            if not isinstance(ch, ObstacleChannel):
                raise self._runtime_error("channel_recv() expects a Channel argument", inst)
            return ch.recv()
        if name == "channel_len":
            ch = arg_vals[0]
            if not isinstance(ch, ObstacleChannel):
                raise self._runtime_error("channel_len() expects a Channel argument", inst)
            return ch.length()
        if name == "task_await":
            t = arg_vals[0]
            return t.await_result() if isinstance(t, ObstacleTask) else t
        if name == "sleep_ms":
            ms = max(0, int(arg_vals[0]))
            time.sleep(ms / 1000.0)
            return None

        # --- Extended Math Built-ins ---
        if name == "floor":
            return int(math.floor(float(arg_vals[0])))
        if name == "ceil":
            return int(math.ceil(float(arg_vals[0])))
        if name == "round":
            return int(round(float(arg_vals[0])))
        if name == "pow":
            return float(math.pow(float(arg_vals[0]), float(arg_vals[1])))
        if name == "log":
            return float(math.log(float(arg_vals[0])))
        if name == "pi":
            return float(math.pi)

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
            bound_params: Dict[str, Any] = {}
            pos_idx = 0
            for val, a_name in zip(arg_vals, arg_names):
                if a_name is not None:
                    bound_params[a_name] = val
                else:
                    if pos_idx >= len(fn_def.params):
                        raise self._runtime_error(
                            f"Function '{name}' expected at most {len(fn_def.params)} arguments, got {len(arg_vals)}",
                            inst,
                        )
                    bound_params[fn_def.params[pos_idx]] = val
                    pos_idx += 1

            # Fill missing parameters from serialized defaults if available
            for idx, p_name in enumerate(fn_def.params):
                if p_name not in bound_params:
                    if idx < len(fn_def.param_defaults) and fn_def.param_defaults[idx] is not None:
                        bound_params[p_name] = fn_def.param_defaults[idx]["value"]
                    else:
                        raise self._runtime_error(
                            f"Function '{name}' missing required argument '{p_name}'",
                            inst,
                        )

            fn_scope = LexicalScope(parent=self.global_scope)
            for p_name in fn_def.params:
                fn_scope.define(f"%{p_name}", bound_params[p_name], mutable=False)
            return self._run_instruction_stream(
                instructions=fn_def.instructions,
                initial_scope=fn_scope,
                current_fn_return_type=fn_def.return_type,
            )

        raise self._runtime_error(f"Undefined function '{name}'", inst)
