"""
OBIR-Level Interactive & Scriptable Debugger for the OBSTACLE Virtual Machine.

Reuses the existing OBIRModule instruction representation and runtime Interpreter
semantics while maintaining an explicit frame stack (`DebugFrame`) so execution
can pause on any OBIR instruction or source line, step into/over/out of function calls,
inspect variables, registers, and call stacks, and trap runtime errors in-place.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from compiler.diagnostics.errors import ObstacleRuntimeError
from compiler.ir.obir import OBIRGenerator, OBIRInstruction, OBIRModule
from compiler.lexer.lexer import Lexer
from compiler.parser.parser import Parser
from compiler.semantic.analyzer import SemanticAnalyzer
from runtime.interpreter import (
    Interpreter,
    LexicalScope,
    ObstacleChannel,
    ObstacleStructInstance,
    ObstacleTask,
    ObstacleTensor,
    format_obstacle_value,
)


@dataclass
class DebugFrame:
    """Represents a single active activation record on the OBIR VM call stack."""

    frame_id: int
    function_name: str
    instructions: List[OBIRInstruction]
    scope: LexicalScope
    registers: Dict[str, Any] = field(default_factory=dict)
    label_table: Dict[str, int] = field(default_factory=dict)
    pc: int = 0
    call_site_line: int = 1
    call_site_column: int = 1
    return_dest_reg: Optional[str] = None
    return_type: Optional[str] = None
    try_stack: List[Tuple[str, LexicalScope]] = field(default_factory=list)
    last_error: Optional[ObstacleStructInstance] = None

    def __post_init__(self) -> None:
        if not self.label_table:
            for idx, inst in enumerate(self.instructions):
                if inst.opcode == "LABEL" and inst.dest:
                    self.label_table[inst.dest] = idx

    @property
    def current_instruction(self) -> Optional[OBIRInstruction]:
        if 0 <= self.pc < len(self.instructions):
            return self.instructions[self.pc]
        return None


@dataclass
class DebuggerSnapshot:
    """Complete serializable state of the OBIR debugger at a pause/termination point."""

    state: str  # "paused", "breakpoint", "step", "error_paused", "terminated"
    reason: str
    step_count: int
    current_frame: str
    pc: int
    line: int
    column: int
    source_line: str
    instruction: str
    opcode: str
    locals: Dict[str, dict]
    globals: Dict[str, dict]
    registers: Dict[str, str]
    call_stack: List[dict]
    stdout: List[str]
    runtime_error: Optional[dict] = None

    def to_dict(self) -> dict:
        return {
            "state": self.state,
            "reason": self.reason,
            "step_count": self.step_count,
            "current_frame": self.current_frame,
            "pc": self.pc,
            "line": self.line,
            "column": self.column,
            "source_line": self.source_line,
            "instruction": self.instruction,
            "opcode": self.opcode,
            "locals": self.locals,
            "globals": self.globals,
            "registers": self.registers,
            "call_stack": self.call_stack,
            "stdout": list(self.stdout),
            "runtime_error": self.runtime_error,
        }


class OBIRDebugger:
    """
    Stateful, step-by-step OBIR Virtual Machine Debugger.
    Supports:
      - Line breakpoints, OBIR PC breakpoints, and function entry breakpoints
      - step_into (source line or single OBIR instruction)
      - step_over (source line or single OBIR instruction)
      - step_out (finish current function frame)
      - continue_execution (run until next breakpoint, error, or HALT)
      - inspect_variables (lexical scope variables + active OBIR registers)
      - inspect_call_stack (full frame backtrace with source & OBIR coordinates)
      - inspect_runtime_error (traps ObstacleRuntimeError with full crash frame intact)
    """

    MAX_STEPS = 100_000

    def __init__(
        self,
        obir_module: OBIRModule,
        source: str = "",
        filename: str = "<input>",
    ) -> None:
        self.module = obir_module
        self.source = source
        self.source_lines = source.replace("\r\n", "\n").split("\n") if source else []
        self.filename = filename
        self.vm_helper = Interpreter(source=source, filename=filename)
        self.vm_helper.module = obir_module

        # Breakpoints
        self.line_breakpoints: Set[int] = set()
        self.ir_breakpoints: Set[Tuple[str, int]] = set()
        self.function_breakpoints: Set[str] = set()

        # Execution state
        self.global_scope = LexicalScope()
        self.call_stack: List[DebugFrame] = []
        self.stdout: List[str] = []
        self.step_count: int = 0
        self.frame_counter: int = 0
        self.state: str = "paused"
        self.stop_reason: str = "entry"
        self.trapped_error: Optional[ObstacleRuntimeError] = None
        self.return_value: Any = None
        self._last_stopped_location: Optional[Tuple[int, int]] = None  # (frame_id, line)

        self.reset()

    @classmethod
    def from_source(cls, source: str, filename: str = "<input>") -> "OBIRDebugger":
        """Compiles .obs source through the existing Lexer -> Parser -> SemanticAnalyzer -> OBIRGenerator."""
        tokens = Lexer(source, filename=filename).tokenize()
        program = Parser(tokens, source=source, filename=filename).parse()
        SemanticAnalyzer(source=source, filename=filename).analyze(program)
        obir_mod = OBIRGenerator().generate(program)
        return cls(obir_module=obir_mod, source=source, filename=filename)

    def reset(self) -> None:
        self.global_scope = LexicalScope()
        self.stdout = []
        self.step_count = 0
        self.frame_counter = 1
        self.trapped_error = None
        self.return_value = None
        self._last_stopped_location = None

        entry_frame = DebugFrame(
            frame_id=self.frame_counter,
            function_name=f"<module:{self.module.name}>",
            instructions=self.module.entry_instructions,
            scope=self.global_scope,
            pc=0,
        )
        self.call_stack = [entry_frame]
        self._skip_non_executable_labels()
        self.state = "paused"
        self.stop_reason = "entry"

    # -------------------------------------------------------------------------
    # Breakpoint Management
    # -------------------------------------------------------------------------

    def set_line_breakpoint(self, line: int) -> None:
        self.line_breakpoints.add(int(line))

    def remove_line_breakpoint(self, line: int) -> None:
        self.line_breakpoints.discard(int(line))

    def set_ir_breakpoint(self, frame_name: str, pc: int) -> None:
        self.ir_breakpoints.add((frame_name, int(pc)))

    def set_function_breakpoint(self, fn_name: str) -> None:
        self.function_breakpoints.add(fn_name)

    def clear_breakpoints(self) -> None:
        self.line_breakpoints.clear()
        self.ir_breakpoints.clear()
        self.function_breakpoints.clear()

    # -------------------------------------------------------------------------
    # Execution Control: Step Into, Step Over, Step Out, Continue
    # -------------------------------------------------------------------------

    def step_instruction(self) -> DebuggerSnapshot:
        """Executes exactly one non-label OBIR instruction, stepping into calls."""
        if self.state in ("terminated", "error_paused"):
            return self.get_snapshot()

        self._execute_single_obir_step()
        if self.state not in ("terminated", "error_paused"):
            self._skip_non_executable_labels()
            self.state = "step"
            self.stop_reason = "step_instruction"
            self._record_stop_location()
        return self.get_snapshot()

    def step_into(self, instruction_mode: bool = False) -> DebuggerSnapshot:
        """
        Steps to the next source line (or next OBIR instruction if instruction_mode=True),
        entering any called user functions.
        """
        if instruction_mode:
            return self.step_instruction()
        if self.state in ("terminated", "error_paused"):
            return self.get_snapshot()

        start_depth = len(self.call_stack)
        start_line = self._current_line()

        while self.state not in ("terminated", "error_paused"):
            self._execute_single_obir_step()
            if self.state in ("terminated", "error_paused"):
                break
            self._skip_non_executable_labels()
            if not self.call_stack:
                self.state = "terminated"
                self.stop_reason = "halted"
                break

            curr_depth = len(self.call_stack)
            curr_line = self._current_line()

            if self._is_breakpoint_hit(ignore_last=True):
                self.state = "breakpoint"
                self.stop_reason = f"breakpoint at line {curr_line}"
                self._record_stop_location()
                break

            # Stop as soon as we enter a new function frame OR move to a different source line
            if curr_depth != start_depth or curr_line != start_line:
                self.state = "step"
                self.stop_reason = "step_into"
                self._record_stop_location()
                break

        return self.get_snapshot()

    def step_over(self, instruction_mode: bool = False) -> DebuggerSnapshot:
        """
        Steps to the next source line (or next OBIR instruction) at the current or
        shallower call stack depth, stepping over inner function calls.
        """
        if self.state in ("terminated", "error_paused"):
            return self.get_snapshot()

        start_depth = len(self.call_stack)
        start_line = self._current_line()

        while self.state not in ("terminated", "error_paused"):
            self._execute_single_obir_step()
            if self.state in ("terminated", "error_paused"):
                break
            self._skip_non_executable_labels()
            if not self.call_stack:
                self.state = "terminated"
                self.stop_reason = "halted"
                break

            curr_depth = len(self.call_stack)
            curr_line = self._current_line()

            if self._is_breakpoint_hit(ignore_last=True):
                self.state = "breakpoint"
                self.stop_reason = f"breakpoint at line {curr_line}"
                self._record_stop_location()
                break

            if curr_depth <= start_depth and (instruction_mode or curr_line != start_line or curr_depth < start_depth):
                self.state = "step"
                self.stop_reason = "step_over"
                self._record_stop_location()
                break

        return self.get_snapshot()

    def step_out(self) -> DebuggerSnapshot:
        """Continues execution until the current function frame returns to its caller."""
        if self.state in ("terminated", "error_paused"):
            return self.get_snapshot()

        start_depth = len(self.call_stack)
        while self.state not in ("terminated", "error_paused"):
            self._execute_single_obir_step()
            if self.state in ("terminated", "error_paused"):
                break
            self._skip_non_executable_labels()
            if not self.call_stack:
                self.state = "terminated"
                self.stop_reason = "halted"
                break

            curr_depth = len(self.call_stack)
            curr_line = self._current_line()

            if self._is_breakpoint_hit(ignore_last=True):
                self.state = "breakpoint"
                self.stop_reason = f"breakpoint at line {curr_line}"
                self._record_stop_location()
                break

            if curr_depth < start_depth:
                self.state = "step"
                self.stop_reason = "step_out"
                self._record_stop_location()
                break

        return self.get_snapshot()

    def continue_execution(self) -> DebuggerSnapshot:
        """Runs continuously until a breakpoint is hit, a runtime error occurs, or HALT is reached."""
        if self.state in ("terminated", "error_paused"):
            return self.get_snapshot()

        # Check if we are paused at entry right on a breakpoint before having stopped there yet
        if self._is_breakpoint_hit(ignore_last=True):
            curr_line = self._current_line()
            self.state = "breakpoint"
            self.stop_reason = f"breakpoint at line {curr_line}"
            self._record_stop_location()
            return self.get_snapshot()

        while self.state not in ("terminated", "error_paused"):
            self._execute_single_obir_step()
            if self.state in ("terminated", "error_paused"):
                break
            self._skip_non_executable_labels()
            if not self.call_stack:
                self.state = "terminated"
                self.stop_reason = "halted"
                break

            if self._is_breakpoint_hit(ignore_last=True):
                curr_line = self._current_line()
                self.state = "breakpoint"
                self.stop_reason = f"breakpoint at line {curr_line}"
                self._record_stop_location()
                break

        return self.get_snapshot()

    # -------------------------------------------------------------------------
    # State Inspection: Variables, Registers, Call Stack, Runtime Error
    # -------------------------------------------------------------------------

    def inspect_variables(self) -> Dict[str, Any]:
        """Returns locals, globals, and OBIR registers for the active stack frame."""
        globals_out: Dict[str, dict] = {}
        for k, v in self.global_scope.values.items():
            clean = k.lstrip("%")
            globals_out[clean] = {
                "value": format_obstacle_value(v),
                "type": self._value_type_name(v),
                "mutable": bool(self.global_scope.mutability.get(k, False)),
            }

        locals_out: Dict[str, dict] = {}
        registers_out: Dict[str, str] = {}

        if self.call_stack:
            top = self.call_stack[-1]
            # Walk scope chain up to global_scope
            chain: List[LexicalScope] = []
            cur: Optional[LexicalScope] = top.scope
            while cur is not None:
                chain.append(cur)
                if cur is self.global_scope:
                    break
                cur = cur.parent
            for sc in reversed(chain):
                for k, v in sc.values.items():
                    clean = k.lstrip("%")
                    locals_out[clean] = {
                        "value": format_obstacle_value(v),
                        "type": self._value_type_name(v),
                        "mutable": bool(sc.mutability.get(k, False)),
                    }
            for reg_k, reg_v in top.registers.items():
                registers_out[reg_k] = format_obstacle_value(reg_v)

        return {
            "locals": locals_out,
            "globals": globals_out,
            "registers": registers_out,
        }

    def inspect_call_stack(self) -> List[dict]:
        """Returns the live OBIR call stack from outermost frame to innermost active frame."""
        stack_out: List[dict] = []
        for depth, frame in enumerate(self.call_stack):
            inst = frame.current_instruction
            line = inst.line if inst else frame.call_site_line
            col = inst.column if inst else frame.call_site_column
            frame_vars: Dict[str, str] = {}
            for k, v in frame.scope.values.items():
                frame_vars[k.lstrip("%")] = format_obstacle_value(v)
            stack_out.append(
                {
                    "depth": depth,
                    "frame_id": frame.frame_id,
                    "function": frame.function_name,
                    "pc": frame.pc,
                    "line": line,
                    "column": col,
                    "source_line": self._get_source_line(line),
                    "instruction": inst.format_line().strip() if inst else "HALT",
                    "opcode": inst.opcode if inst else "HALT",
                    "variables": frame_vars,
                }
            )
        return stack_out

    def inspect_runtime_error(self) -> Optional[dict]:
        """Returns detailed diagnostic information if execution trapped a runtime error."""
        if self.trapped_error is None:
            return None
        top = self.call_stack[-1] if self.call_stack else None
        inst = top.current_instruction if top else None
        return {
            "stage": self.trapped_error.stage,
            "message": self.trapped_error.message,
            "line": self.trapped_error.line,
            "column": self.trapped_error.column,
            "filename": self.trapped_error.filename,
            "formatted": self.trapped_error.format_diagnostic(),
            "faulting_frame": top.function_name if top else "<none>",
            "faulting_pc": top.pc if top else 0,
            "faulting_instruction": inst.format_line().strip() if inst else "<none>",
            "faulting_opcode": inst.opcode if inst else "<none>",
        }

    def get_snapshot(self) -> DebuggerSnapshot:
        top = self.call_stack[-1] if self.call_stack else None
        inst = top.current_instruction if top else None
        line = inst.line if inst else 1
        col = inst.column if inst else 1
        var_info = self.inspect_variables()
        return DebuggerSnapshot(
            state=self.state,
            reason=self.stop_reason,
            step_count=self.step_count,
            current_frame=top.function_name if top else "<terminated>",
            pc=top.pc if top else 0,
            line=line,
            column=col,
            source_line=self._get_source_line(line),
            instruction=inst.format_line().strip() if inst else "HALT",
            opcode=inst.opcode if inst else "HALT",
            locals=var_info["locals"],
            globals=var_info["globals"],
            registers=var_info["registers"],
            call_stack=self.inspect_call_stack(),
            stdout=list(self.stdout),
            runtime_error=self.inspect_runtime_error(),
        )

    # -------------------------------------------------------------------------
    # Internal OBIR Single-Instruction Stepper
    # -------------------------------------------------------------------------

    def _skip_non_executable_labels(self) -> None:
        while self.call_stack:
            top = self.call_stack[-1]
            inst = top.current_instruction
            if inst is not None and inst.opcode in ("LABEL", "NOOP"):
                top.pc += 1
            else:
                break

    def _current_line(self) -> int:
        if not self.call_stack:
            return 1
        inst = self.call_stack[-1].current_instruction
        return inst.line if inst else 1

    def _record_stop_location(self) -> None:
        if self.call_stack:
            top = self.call_stack[-1]
            self._last_stopped_location = (top.frame_id, self._current_line())

    def _is_breakpoint_hit(self, ignore_last: bool = True) -> bool:
        if not self.call_stack:
            return False
        top = self.call_stack[-1]
        inst = top.current_instruction
        if inst is None or inst.opcode in ("HALT", "LABEL", "NOOP"):
            return False

        # IR PC breakpoint
        if (top.function_name, top.pc) in self.ir_breakpoints:
            return True

        # Function entry breakpoint (at pc == 0 or first non-label instruction)
        if top.function_name in self.function_breakpoints and top.pc <= 1:
            if not ignore_last or self._last_stopped_location != (top.frame_id, inst.line):
                return True

        # Source line breakpoint
        if inst.line in self.line_breakpoints:
            if not ignore_last or self._last_stopped_location != (top.frame_id, inst.line):
                return True

        return False

    def _read_reg(self, frame: DebugFrame, reg_name: str, inst: OBIRInstruction) -> Any:
        if reg_name in frame.registers:
            return frame.registers[reg_name]
        return frame.scope.get(reg_name, inst, self.filename, self._get_source_line(inst.line))

    def _execute_single_obir_step(self) -> None:
        self._skip_non_executable_labels()
        if not self.call_stack:
            self.state = "terminated"
            self.stop_reason = "halted"
            return

        frame = self.call_stack[-1]
        inst = frame.current_instruction
        if inst is None:
            self.call_stack.pop()
            if not self.call_stack:
                self.state = "terminated"
                self.stop_reason = "halted"
            return

        self.step_count += 1
        if self.step_count > self.MAX_STEPS:
            self.trapped_error = ObstacleRuntimeError(
                f"Execution step budget ({self.MAX_STEPS} OBIR instructions) exceeded",
                line=inst.line,
                column=inst.column,
                source_line=self._get_source_line(inst.line),
                filename=self.filename,
            )
            self.state = "error_paused"
            self.stop_reason = "runtime_error"
            return

        op = inst.opcode
        try:
            if op == "HALT":
                self.call_stack.clear()
                self.state = "terminated"
                self.stop_reason = "halted"
                return

            if op == "RET_VOID":
                ret_dest = frame.return_dest_reg
                self.call_stack.pop()
                if self.call_stack and ret_dest:
                    self.call_stack[-1].registers[ret_dest] = None
                elif not self.call_stack:
                    self.state = "terminated"
                    self.stop_reason = "halted"
                return

            if op == "RET":
                ret_val = self._read_reg(frame, inst.operands[0], inst)
                ret_dest = frame.return_dest_reg
                self.return_value = ret_val
                self.call_stack.pop()
                if self.call_stack and ret_dest:
                    self.call_stack[-1].registers[ret_dest] = ret_val
                elif not self.call_stack:
                    self.state = "terminated"
                    self.stop_reason = "halted"
                return

            if op == "PUSH_SCOPE":
                frame.scope = LexicalScope(parent=frame.scope)
                frame.pc += 1
                return

            if op == "POP_SCOPE":
                if frame.scope.parent is not None:
                    frame.scope = frame.scope.parent
                frame.pc += 1
                return

            if op == "TRY_BEGIN":
                frame.try_stack.append((inst.operands[0], frame.scope))
                frame.pc += 1
                return

            if op == "TRY_END":
                if frame.try_stack:
                    frame.try_stack.pop()
                frame.pc += 1
                return

            if op == "LOAD_ERR":
                frame.registers[inst.dest] = frame.last_error or ObstacleStructInstance(
                    "Error", {"message": "", "line": inst.line, "column": inst.column}
                )
                frame.pc += 1
                return

            if op == "RAISE":
                raw_err = self._read_reg(frame, inst.operands[0], inst)
                if isinstance(raw_err, ObstacleStructInstance) and raw_err.type_name == "Error":
                    msg = str(raw_err.fields.get("message", "Runtime error"))
                else:
                    msg = format_obstacle_value(raw_err)
                raise ObstacleRuntimeError(
                    msg,
                    line=inst.line,
                    column=inst.column,
                    source_line=self._get_source_line(inst.line),
                    filename=self.filename,
                )

            if op == "TRY_UNWRAP":
                val = self._read_reg(frame, inst.operands[0], inst)
                if isinstance(val, ObstacleStructInstance) and val.type_name == "Result":
                    if val.fields.get("ok"):
                        frame.registers[inst.dest] = val.fields.get("value")
                    else:
                        if frame.return_type and frame.return_type.startswith("Result"):
                            ret_dest = frame.return_dest_reg
                            self.return_value = val
                            self.call_stack.pop()
                            if self.call_stack and ret_dest:
                                self.call_stack[-1].registers[ret_dest] = val
                            elif not self.call_stack:
                                self.state = "terminated"
                                self.stop_reason = "halted"
                            return
                        raise ObstacleRuntimeError(
                            str(val.fields.get("error", "Result contained an Err value")),
                            line=inst.line,
                            column=inst.column,
                            source_line=self._get_source_line(inst.line),
                            filename=self.filename,
                        )
                elif isinstance(val, ObstacleStructInstance) and val.type_name == "Option":
                    if val.fields.get("has_value"):
                        frame.registers[inst.dest] = val.fields.get("value")
                    else:
                        if frame.return_type and frame.return_type.startswith("Option"):
                            ret_dest = frame.return_dest_reg
                            self.return_value = val
                            self.call_stack.pop()
                            if self.call_stack and ret_dest:
                                self.call_stack[-1].registers[ret_dest] = val
                            elif not self.call_stack:
                                self.state = "terminated"
                                self.stop_reason = "halted"
                            return
                        raise ObstacleRuntimeError(
                            "Cannot unwrap None Option value",
                            line=inst.line,
                            column=inst.column,
                            source_line=self._get_source_line(inst.line),
                            filename=self.filename,
                        )
                else:
                    frame.registers[inst.dest] = val
                frame.pc += 1
                return

            if op == "CONST_INT":
                frame.registers[inst.dest] = int(inst.operands[0])
            elif op == "CONST_FLOAT":
                frame.registers[inst.dest] = float(inst.operands[0])
            elif op == "CONST_STR":
                frame.registers[inst.dest] = inst.operands[0]
            elif op == "CONST_BOOL":
                frame.registers[inst.dest] = inst.operands[0].lower() == "true"
            elif op == "COPY":
                frame.registers[inst.dest] = self._read_reg(frame, inst.operands[0], inst)
            elif op == "LET_BIND":
                val = self._read_reg(frame, inst.operands[0], inst)
                frame.scope.define(inst.dest, val, mutable=False)
            elif op == "MUT_ALLOC":
                val = self._read_reg(frame, inst.operands[0], inst)
                frame.scope.define(inst.dest, val, mutable=True)
            elif op == "LOAD":
                var_name = inst.operands[0]
                frame.registers[inst.dest] = frame.scope.get(
                    var_name, inst, self.filename, self._get_source_line(inst.line)
                )
            elif op == "STORE":
                val = self._read_reg(frame, inst.operands[0], inst)
                frame.scope.assign(
                    inst.dest, val, inst, self.filename, self._get_source_line(inst.line)
                )
            elif op == "RANGE":
                start_v = int(self._read_reg(frame, inst.operands[0], inst))
                end_v = int(self._read_reg(frame, inst.operands[1], inst))
                inclusive = inst.operands[2].lower() == "true"
                frame.registers[inst.dest] = list(range(start_v, end_v + 1 if inclusive else end_v))
            elif op == "CAST":
                val = self._read_reg(frame, inst.operands[0], inst)
                frame.registers[inst.dest] = self.vm_helper._apply_cast(val, inst.operands[1], inst)
            elif op == "UNARY_OP":
                u_op = inst.operands[0]
                operand_val = self._read_reg(frame, inst.operands[1], inst)
                if u_op == "not":
                    frame.registers[inst.dest] = not bool(operand_val)
                elif u_op == "-":
                    if isinstance(operand_val, ObstacleTensor):
                        frame.registers[inst.dest] = operand_val._elementwise(-1.0, lambda a, b: a * b)
                    else:
                        frame.registers[inst.dest] = -operand_val
                else:
                    frame.registers[inst.dest] = +operand_val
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
                left_val = self._read_reg(frame, inst.operands[0], inst)
                right_val = self._read_reg(frame, inst.operands[1], inst)
                frame.registers[inst.dest] = self.vm_helper._apply_obir_binary(op, left_val, right_val, inst)
            elif op == "BRANCH_FALSE":
                cond_val = self._read_reg(frame, inst.operands[0], inst)
                target_label = inst.operands[1]
                if not bool(cond_val):
                    frame.pc = frame.label_table[target_label]
                    return
            elif op == "BRANCH_TRUE":
                cond_val = self._read_reg(frame, inst.operands[0], inst)
                target_label = inst.operands[1]
                if bool(cond_val):
                    frame.pc = frame.label_table[target_label]
                    return
            elif op == "JUMP":
                target_label = inst.operands[0]
                frame.pc = frame.label_table[target_label]
                return
            elif op == "LIST_NEW":
                frame.registers[inst.dest] = [self._read_reg(frame, r, inst) for r in inst.operands]
            elif op == "TENSOR_NEW":
                raw = self._read_reg(frame, inst.operands[0], inst)
                try:
                    frame.registers[inst.dest] = ObstacleTensor(raw)
                except Exception as exc:
                    raise ObstacleRuntimeError(
                        str(exc),
                        line=inst.line,
                        column=inst.column,
                        source_line=self._get_source_line(inst.line),
                        filename=self.filename,
                    ) from exc
            elif op == "ITER_LEN":
                seq = self._read_reg(frame, inst.operands[0], inst)
                items = seq.data if isinstance(seq, ObstacleTensor) else seq
                if not isinstance(items, (list, str)):
                    raise ObstacleRuntimeError(
                        "For-loop target is not iterable",
                        line=inst.line,
                        column=inst.column,
                        source_line=self._get_source_line(inst.line),
                        filename=self.filename,
                    )
                frame.registers[inst.dest] = len(items)
            elif op == "INDEX_GET":
                obj = self._read_reg(frame, inst.operands[0], inst)
                idx = self._read_reg(frame, inst.operands[1], inst)
                if isinstance(obj, dict):
                    key = str(idx)
                    if key in obj:
                        frame.registers[inst.dest] = obj[key]
                    else:
                        raise ObstacleRuntimeError(
                            f"Key '{key}' not found in Map",
                            line=inst.line,
                            column=inst.column,
                            source_line=self._get_source_line(inst.line),
                            filename=self.filename,
                        )
                else:
                    target_list = obj.data if isinstance(obj, ObstacleTensor) else obj
                    if isinstance(target_list, (list, str)) and isinstance(idx, int):
                        if 0 <= idx < len(target_list):
                            frame.registers[inst.dest] = target_list[idx]
                        else:
                            raise ObstacleRuntimeError(
                                f"Index {idx} out of bounds for length {len(target_list)}",
                                line=inst.line,
                                column=inst.column,
                                source_line=self._get_source_line(inst.line),
                                filename=self.filename,
                            )
                    else:
                        raise ObstacleRuntimeError(
                            "Invalid index operation",
                            line=inst.line,
                            column=inst.column,
                            source_line=self._get_source_line(inst.line),
                            filename=self.filename,
                        )
            elif op == "INDEX_SET":
                obj = self._read_reg(frame, inst.dest, inst)
                idx = self._read_reg(frame, inst.operands[0], inst)
                val = self._read_reg(frame, inst.operands[1], inst)
                if isinstance(obj, dict):
                    obj[str(idx)] = val
                elif isinstance(obj, list) and isinstance(idx, int):
                    if 0 <= idx < len(obj):
                        obj[idx] = val
                    else:
                        raise ObstacleRuntimeError(
                            f"Index {idx} out of bounds for assignment",
                            line=inst.line,
                            column=inst.column,
                            source_line=self._get_source_line(inst.line),
                            filename=self.filename,
                        )
                else:
                    raise ObstacleRuntimeError(
                        "Invalid index assignment target",
                        line=inst.line,
                        column=inst.column,
                        source_line=self._get_source_line(inst.line),
                        filename=self.filename,
                    )
            elif op == "GET_FIELD":
                obj = self._read_reg(frame, inst.operands[0], inst)
                prop_name = inst.operands[1]
                if isinstance(obj, ObstacleStructInstance):
                    if prop_name in obj.fields:
                        frame.registers[inst.dest] = obj.fields[prop_name]
                    else:
                        raise ObstacleRuntimeError(
                            f"Field '{prop_name}' does not exist on '{obj.type_name}'",
                            line=inst.line,
                            column=inst.column,
                            source_line=self._get_source_line(inst.line),
                            filename=self.filename,
                        )
                elif isinstance(obj, ObstacleTensor):
                    if prop_name == "shape":
                        frame.registers[inst.dest] = obj.shape
                    elif prop_name == "size":
                        frame.registers[inst.dest] = obj.size
                    elif prop_name == "ndim":
                        frame.registers[inst.dest] = obj.ndim
                    else:
                        raise ObstacleRuntimeError(
                            f"Cannot access property '{prop_name}' on Tensor",
                            line=inst.line,
                            column=inst.column,
                            source_line=self._get_source_line(inst.line),
                            filename=self.filename,
                        )
                else:
                    raise ObstacleRuntimeError(
                        f"Cannot access property '{prop_name}'",
                        line=inst.line,
                        column=inst.column,
                        source_line=self._get_source_line(inst.line),
                        filename=self.filename,
                    )
            elif op == "SET_FIELD":
                obj = self._read_reg(frame, inst.dest, inst)
                prop_name = inst.operands[0]
                val = self._read_reg(frame, inst.operands[1], inst)
                if isinstance(obj, ObstacleStructInstance):
                    obj.fields[prop_name] = val
                else:
                    raise ObstacleRuntimeError(
                        "Cannot assign property on non-struct value",
                        line=inst.line,
                        column=inst.column,
                        source_line=self._get_source_line(inst.line),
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
                        arg_vals.append(self._read_reg(frame, r, inst))
                    else:
                        arg_names.append(None)
                        arg_vals.append(self._read_reg(frame, raw_arg, inst))

                # User-defined function call pushes a new DebugFrame onto call_stack!
                if callee_name in self.module.functions:
                    fn_def = self.module.functions[callee_name]
                    bound_params: Dict[str, Any] = {}
                    pos_idx = 0
                    for val, a_name in zip(arg_vals, arg_names):
                        if a_name is not None:
                            bound_params[a_name] = val
                        else:
                            if pos_idx >= len(fn_def.params):
                                raise ObstacleRuntimeError(
                                    f"Function '{callee_name}' expected at most {len(fn_def.params)} arguments, got {len(arg_vals)}",
                                    line=inst.line,
                                    column=inst.column,
                                    source_line=self._get_source_line(inst.line),
                                    filename=self.filename,
                                )
                            bound_params[fn_def.params[pos_idx]] = val
                            pos_idx += 1

                    for idx, p_name in enumerate(fn_def.params):
                        if p_name not in bound_params:
                            if idx < len(fn_def.param_defaults) and fn_def.param_defaults[idx] is not None:
                                bound_params[p_name] = fn_def.param_defaults[idx]["value"]
                            else:
                                raise ObstacleRuntimeError(
                                    f"Function '{callee_name}' missing required argument '{p_name}'",
                                    line=inst.line,
                                    column=inst.column,
                                    source_line=self._get_source_line(inst.line),
                                    filename=self.filename,
                                )

                    fn_scope = LexicalScope(parent=self.global_scope)
                    for p_name in fn_def.params:
                        fn_scope.define(f"%{p_name}", bound_params[p_name], mutable=False)

                    # Advance caller's PC so when callee returns, caller moves to next instruction
                    frame.pc += 1
                    self.frame_counter += 1
                    callee_frame = DebugFrame(
                        frame_id=self.frame_counter,
                        function_name=callee_name,
                        instructions=fn_def.instructions,
                        scope=fn_scope,
                        pc=0,
                        call_site_line=inst.line,
                        call_site_column=inst.column,
                        return_dest_reg=inst.dest,
                        return_type=fn_def.return_type,
                    )
                    self.call_stack.append(callee_frame)
                    return

                # Built-in function or struct constructor executes synchronously
                self.vm_helper.stdout = self.stdout
                frame.registers[inst.dest] = self.vm_helper._exec_call(
                    callee_name, arg_vals, arg_names, inst
                )
            elif op == "SPAWN":
                callee_name = inst.operands[0]
                raw_args = inst.operands[1:]
                arg_vals = []
                arg_names = []
                for raw_arg in raw_args:
                    if "=" in raw_arg and not raw_arg.startswith("%"):
                        k, r = raw_arg.split("=", 1)
                        arg_names.append(k)
                        arg_vals.append(self._read_reg(frame, r, inst))
                    else:
                        arg_names.append(None)
                        arg_vals.append(self._read_reg(frame, raw_arg, inst))
                self.vm_helper.stdout = self.stdout
                self.vm_helper.global_scope = self.global_scope
                if callee_name == "__obs_wrap_task":
                    wrapped = arg_vals[0] if arg_vals else None
                    fut = self.vm_helper._get_executor().submit(lambda v=wrapped: v)
                else:
                    fut = self.vm_helper._get_executor().submit(
                        self.vm_helper._exec_call, callee_name, list(arg_vals), list(arg_names), inst
                    )
                frame.registers[inst.dest] = ObstacleTask(fut)
            elif op == "AWAIT":
                task_val = self._read_reg(frame, inst.operands[0], inst)
                frame.registers[inst.dest] = (
                    task_val.await_result() if isinstance(task_val, ObstacleTask) else task_val
                )

            frame.pc += 1

        except ObstacleRuntimeError as err:
            # Unwind into an active `attempt`/`rescue` handler if one exists in the call stack
            while self.call_stack:
                cur_f = self.call_stack[-1]
                if cur_f.try_stack:
                    rescue_label, saved_scope = cur_f.try_stack.pop()
                    cur_f.scope = saved_scope
                    cur_f.last_error = ObstacleStructInstance(
                        "Error",
                        {"message": err.message, "line": err.line, "column": err.column},
                    )
                    cur_f.pc = cur_f.label_table[rescue_label]
                    return
                if len(self.call_stack) == 1:
                    break
                # Only pop frames if an outer frame actually has a rescue handler
                if any(f.try_stack for f in self.call_stack[:-1]):
                    self.call_stack.pop()
                else:
                    break

            # Trap uncaught runtime error without popping the faulting frame!
            self.trapped_error = err
            self.state = "error_paused"
            self.stop_reason = "runtime_error"

    def _get_source_line(self, line_num: int) -> str:
        if 1 <= line_num <= len(self.source_lines):
            return self.source_lines[line_num - 1]
        return ""

    @staticmethod
    def _value_type_name(val: Any) -> str:
        if val is None:
            return "Void"
        if isinstance(val, bool):
            return "Bool"
        if isinstance(val, int):
            return "Int"
        if isinstance(val, float):
            return "Float64"
        if isinstance(val, str):
            return "String"
        if isinstance(val, list):
            return "List"
        if isinstance(val, ObstacleTensor):
            return "Tensor"
        if isinstance(val, ObstacleStructInstance):
            return val.type_name
        return type(val).__name__

    # -------------------------------------------------------------------------
    # Scripted & Interactive Command Execution (`obs debug`)
    # -------------------------------------------------------------------------

    def execute_command(self, raw_cmd: str) -> dict:
        """Executes a debugger REPL command (`b 5`, `s`, `n`, `finish`, `c`, `vars`, `bt`, `error`)."""
        parts = raw_cmd.strip().split()
        if not parts:
            return self.get_snapshot().to_dict()

        cmd = parts[0].lower()
        arg = parts[1] if len(parts) > 1 else None

        if cmd in ("b", "break", "breakpoint"):
            if arg is not None:
                if arg.isdigit():
                    line_no = int(arg)
                    self.set_line_breakpoint(line_no)
                    snap = self.get_snapshot().to_dict()
                    snap["command_output"] = f"Breakpoint set at line {line_no}"
                    return snap
                else:
                    self.set_function_breakpoint(arg)
                    snap = self.get_snapshot().to_dict()
                    snap["command_output"] = f"Function breakpoint set on '{arg}'"
                    return snap
        elif cmd in ("d", "delete", "clear"):
            if arg and arg.isdigit():
                self.remove_line_breakpoint(int(arg))
            else:
                self.clear_breakpoints()
            snap = self.get_snapshot().to_dict()
            snap["command_output"] = "Breakpoint(s) cleared"
            return snap
        elif cmd in ("s", "step", "step_into"):
            return self.step_into().to_dict()
        elif cmd in ("si", "stepi"):
            return self.step_instruction().to_dict()
        elif cmd in ("n", "next", "step_over"):
            return self.step_over().to_dict()
        elif cmd in ("f", "finish", "step_out", "out"):
            return self.step_out().to_dict()
        elif cmd in ("c", "cont", "continue"):
            return self.continue_execution().to_dict()
        elif cmd in ("vars", "locals", "v"):
            snap = self.get_snapshot().to_dict()
            snap["command_output"] = f"Locals: {snap['locals']} | Globals: {snap['globals']}"
            return snap
        elif cmd in ("bt", "stack", "backtrace"):
            snap = self.get_snapshot().to_dict()
            frames_str = " -> ".join(f"{fr['function']}:L{fr['line']}@{fr['pc']}" for fr in snap["call_stack"])
            snap["command_output"] = f"Call Stack: {frames_str}"
            return snap
        elif cmd in ("err", "error"):
            snap = self.get_snapshot().to_dict()
            snap["command_output"] = str(snap["runtime_error"])
            return snap
        elif cmd in ("r", "reset", "restart"):
            self.reset()
            return self.get_snapshot().to_dict()

        return self.get_snapshot().to_dict()
