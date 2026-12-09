"""
Phase 4 Verification Suite — OBIR-Level Debugger (`OBIRDebugger`).
Tests breakpoints, step into, step over, step out, continue, variable inspection,
call stack inspection, and runtime error inspection on real OBIR execution.
"""

from __future__ import annotations
import unittest

from runtime.debugger import OBIRDebugger


class TestOBIRDebugger(unittest.TestCase):
    def test_breakpoints_continue_and_variable_inspection(self) -> None:
        source = (
            "module DebugDemo\n"
            "mut total: Int = 10\n"
            "total = total + 25\n"
            "total = total * 2\n"
            "print(total)\n"
        )
        dbg = OBIRDebugger.from_source(source, filename="debug_demo.obs")

        # Set breakpoint at line 4 (`total = total * 2`)
        dbg.set_line_breakpoint(4)
        snap = dbg.continue_execution()

        self.assertEqual(snap.state, "breakpoint")
        self.assertEqual(snap.line, 4)
        # Before line 4 executes, `total` must equal 35 (10 + 25)
        self.assertIn("total", snap.globals)
        self.assertEqual(snap.globals["total"]["value"], "35")
        self.assertTrue(snap.globals["total"]["mutable"])

        # Step over line 4 -> moves to line 5 (`print(total)`) and `total` becomes 70
        snap2 = dbg.step_over()
        self.assertEqual(snap2.line, 5)
        self.assertEqual(snap2.globals["total"]["value"], "70")

        # Continue to completion
        snap_end = dbg.continue_execution()
        self.assertEqual(snap_end.state, "terminated")
        self.assertEqual(snap_end.stdout, ["70"])

    def test_step_into_step_over_step_out_and_call_stack_inspection(self) -> None:
        source = (
            "module CallStackDebug\n"
            "fn helper(x: Int) -> Int:\n"
            "    let doubled: Int = x * 2\n"
            "    return doubled + 1\n"
            "\n"
            "fn compute(a: Int) -> Int:\n"
            "    let first: Int = helper(a)\n"
            "    let second: Int = helper(first)\n"
            "    return second\n"
            "\n"
            "let ans: Int = compute(5)\n"
            "print(ans)\n"
        )
        dbg = OBIRDebugger.from_source(source, filename="callstack.obs")

        # Starts at line 11 (`let ans: Int = compute(5)`)
        init_snap = dbg.get_snapshot()
        self.assertEqual(init_snap.line, 11)
        self.assertEqual(len(init_snap.call_stack), 1)

        # Step INTO `compute(5)`
        s1 = dbg.step_into()
        self.assertEqual(s1.current_frame, "compute")
        self.assertEqual(s1.line, 7)  # `let first: Int = helper(a)`
        self.assertEqual(len(s1.call_stack), 2)
        self.assertEqual(s1.locals["a"]["value"], "5")

        # Step INTO `helper(a)`
        s2 = dbg.step_into()
        self.assertEqual(s2.current_frame, "helper")
        self.assertEqual(s2.line, 3)  # `let doubled: Int = x * 2`
        self.assertEqual(len(s2.call_stack), 3)
        self.assertEqual(s2.locals["x"]["value"], "5")

        # Inspect call stack frames
        stack_names = [frame["function"] for frame in s2.call_stack]
        self.assertEqual(stack_names, ["<module:CallStackDebug>", "compute", "helper"])

        # Step OUT of `helper(a)` back to `compute`
        s3 = dbg.step_out()
        self.assertEqual(s3.current_frame, "compute")
        self.assertEqual(len(s3.call_stack), 2)

        # Step OVER `let second: Int = helper(first)` without entering `helper`
        if s3.line == 7:
            s3 = dbg.step_over()
        self.assertEqual(s3.line, 8)
        s4 = dbg.step_over()
        self.assertEqual(s4.current_frame, "compute")
        self.assertEqual(s4.line, 9)  # `return second`
        self.assertEqual(s4.locals["first"]["value"], "11")
        self.assertEqual(s4.locals["second"]["value"], "23")

        # Continue to end
        final_snap = dbg.continue_execution()
        self.assertEqual(final_snap.state, "terminated")
        self.assertEqual(final_snap.stdout, ["23"])

    def test_runtime_error_inspection_traps_crash_frame_and_variables(self) -> None:
        source = (
            "module CrashInspect\n"
            "fn divide_values(num: Int, denom: Int) -> Int:\n"
            "    let scaled: Int = num * 10\n"
            "    return scaled / denom\n"
            "\n"
            "let res: Int = divide_values(7, 0)\n"
            "print(res)\n"
        )
        dbg = OBIRDebugger.from_source(source, filename="crash.obs")
        snap = dbg.continue_execution()

        self.assertEqual(snap.state, "error_paused")
        self.assertIsNotNone(snap.runtime_error)
        self.assertEqual(snap.runtime_error["line"], 4)
        self.assertEqual(snap.runtime_error["faulting_frame"], "divide_values")
        self.assertEqual(snap.runtime_error["faulting_opcode"], "DIV")
        self.assertIn("Division by zero", snap.runtime_error["message"])

        # Verify that the faulting frame's local variables (`num`, `denom`, `scaled`) are intact
        self.assertEqual(snap.locals["num"]["value"], "7")
        self.assertEqual(snap.locals["denom"]["value"], "0")
        self.assertEqual(snap.locals["scaled"]["value"], "70")
        self.assertEqual(len(snap.call_stack), 2)


if __name__ == "__main__":
    unittest.main()
