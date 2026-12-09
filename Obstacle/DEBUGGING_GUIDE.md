# OBSTACLE OBIR-Level Debugging Guide (`DEBUGGING_GUIDE.md`)

The **OBSTACLE Debugger** (`Obstacle/runtime/debugger.py`, launched via `obs debug`) is a true **OBIR-level virtual machine debugger**. It executes `OBIRModule` instructions step-by-step on an explicit stack of activation frames (`DebugFrame`), mapping every register operation back to `.obs` source lines and columns.

---

## 1. Launching the Debugger

### Interactive REPL Mode

```bash
obs debug Obstacle/examples/factorial.obs
```

### Scripted / Non-Interactive Command Mode

Use `-b <line>` to set initial line breakpoints and `-c "<cmd1>; <cmd2>; ..."` to execute a deterministic command sequence:

```bash
obs debug Obstacle/examples/factorial.obs -c "b 5; c; vars; bt; s; finish; c"
```

### JSON Trace Output Mode

Emit every intermediate `DebuggerSnapshot` as structured JSON:

```bash
obs debug Obstacle/examples/factorial.obs -c "b 5; c; bt; c" --json
```

---

## 2. Debugger Commands Reference

| Command | Aliases | Description |
| :--- | :--- | :--- |
| `break <line\|fn>` | `b`, `breakpoint` | Set a source-line breakpoint (e.g. `b 5`) or function-entry breakpoint (e.g. `b factorial`). |
| `delete [line]` | `d`, `clear` | Remove a specific line breakpoint or clear all breakpoints. |
| `step` | `s`, `step_into` | **Step Into**: Advance to the next source line, entering any called user function frame. |
| `stepi` | `si` | **Step Instruction**: Execute exactly one low-level OBIR instruction. |
| `next` | `n`, `step_over` | **Step Over**: Advance to the next source line at the current or shallower call stack depth, stepping over function calls. |
| `finish` | `f`, `step_out`, `out` | **Step Out**: Continue execution until the current function frame returns to its caller. |
| `continue` | `c`, `cont` | **Continue**: Run until the next breakpoint is hit, a runtime error is trapped, or `HALT` is reached. |
| `vars` | `locals`, `v` | Inspect local variables, global variables, mutability (`let`/`mut`), and active OBIR temporary registers (`%t1`, `%t2`, ...). |
| `bt` | `stack`, `backtrace` | Inspect the full live call stack from `<module:Main>` to the innermost function frame, showing source lines and OBIR program counters (`pc`). |
| `error` | `err` | Inspect the trapped `ObstacleRuntimeError` when paused in `error_paused` state. |
| `reset` | `r`, `restart` | Reset the VM back to program entry (`pc = 0`). |
| `quit` | `q`, `exit` | Exit the interactive debugger session. |

---

## 3. Runtime Error Trapping

When an `ObstacleRuntimeError` occurs (such as `Division by zero` on `DIV` or out-of-bounds `INDEX_GET`), `OBIRDebugger` traps the exception **before** unwinding the call stack:
- The debugger transitions to `state = "error_paused"`.
- The faulting `DebugFrame`, its local variables, its registers, and the exact faulting OBIR instruction (`faulting_opcode`, `faulting_pc`, `faulting_instruction`) remain intact for inspection via `vars`, `bt`, and `error`.

```bash
obs debug Obstacle/examples/err_runtime_div_zero.obs -c "c; error; vars; bt"
```

---

## 4. Verifying the Debugger

```bash
PYTHONPATH=Obstacle python3 -m unittest Obstacle/tests/test_debugger.py -v
```
