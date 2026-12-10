#!/usr/bin/env python3
"""
OBSTACLE CI — Stage F: Cross-Platform Native End-to-End Language Verification
Executes real .obs programs and negative diagnostic tests through the compiled
native Rust compiler + C++20 OBIR Virtual Machine binary (`obs-native`).
Runs identically on Ubuntu Linux x64 and Windows x64.
"""

from __future__ import annotations
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EXAMPLES_DIR = REPO_ROOT / "Obstacle" / "examples"


def find_obs_native_binary() -> Path:
    exe_name = "obs-native.exe" if os.name == "nt" else "obs-native"
    candidates = [
        REPO_ROOT / "Obstacle" / "native" / "rust-compiler" / "target" / "release" / exe_name,
        REPO_ROOT / "Obstacle" / "native" / "rust-compiler" / "target" / "debug" / exe_name,
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError(f"Could not find compiled {exe_name} in target/release or target/debug")


def run_cmd(bin_path: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(bin_path), *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def assert_contains(label: str, actual: str, expected_substrings: list[str]) -> None:
    for sub in expected_substrings:
        if sub not in actual:
            raise AssertionError(
                f"[{label}] Expected output to contain {sub!r}, but got:\n{actual}"
            )


def main() -> int:
    obs_bin = find_obs_native_binary()
    print(f"==> [Stage F] Running end-to-end native language verification using: {obs_bin}")

    # 1. Verify CLI version & built-in self-test
    res_ver = run_cmd(obs_bin, ["--version"])
    if res_ver.returncode != 0:
        raise AssertionError(f"obs-native --version failed: {res_ver.stderr}")
    assert_contains("version", res_ver.stdout, ["OBSTACLE Compiler (obs) v1.0.0", "C++20 OBIR VM"])

    res_test = run_cmd(obs_bin, ["test"])
    if res_test.returncode != 0:
        raise AssertionError(f"obs-native test failed: {res_test.stderr}")
    assert_contains(
        "self-test",
        res_test.stdout,
        ["[PASS]", "[OK] All 4 OBSTACLE v1.0 native Rust compiler + C++20 OBIR VM verification tests passed."],
    )

    # 2. Positive end-to-end .obs program execution across all required language features
    positive_programs: list[tuple[str, Path, list[str]]] = [
        (
            "OBSTACLE v1.0 Specification Showcase (store/change/seal/action/generics/when/match/ranges/borrow/release/attempt/data/interface/agent/network/world/entity)",
            EXAMPLES_DIR / "v1_showcase.obs",
            [
                "Commander: Nirexion | Level: 10/99",
                "Health: 90.0 | Calc: 30.0",
                "Status: Optimal",
                "Tier: Architect",
                "Range 1..=4 sum: 10",
                "Borrowed resource: GPU_Mesh_Buffer_01",
                "Loaded settings: vulkan_high_precision",
                "OBSTACLE v1.0 execution verified",
            ],
        ),
        (
            "AGI + Game Engine Deterministic ECS Simulation",
            EXAMPLES_DIR / "agi_world_simulation.obs",
            [
                "World: FantasyWorld | AI: WorldIntelligence | Ticks: 60",
                "Guardian Pos:",
                "AGI Plan Score:",
                "Scene Nodes: 3",
            ],
        ),
        (
            "Hello World Module",
            EXAMPLES_DIR / "hello.obs",
            ["Welcome to OBSTACLE"],
        ),
        (
            "Acceptance Sum (x + y = 30)",
            EXAMPLES_DIR / "acceptance_sum.obs",
            ["30"],
        ),
        (
            "Variables & Compound Reassignment",
            EXAMPLES_DIR / "variables_reassignment.obs",
            ["Final score: 320"],
        ),
        (
            "Arithmetic & 14-Level Operator Precedence",
            EXAMPLES_DIR / "arithmetic_precedence.obs",
            ["2 + 3 * 4 = 14"],
        ),
        (
            "Conditional Branching",
            EXAMPLES_DIR / "conditionals.obs",
            ["Rank S (Bonus)"],
        ),
        (
            "Nested Indentation Blocks (4 Levels)",
            EXAMPLES_DIR / "nested_blocks.obs",
            ["Nested block total: 51"],
        ),
        (
            "Loops & Range Iteration",
            EXAMPLES_DIR / "loops.obs",
            ["0", "1", "2", "3", "4"],
        ),
        (
            "Functions & Recursion (factorial(5))",
            EXAMPLES_DIR / "factorial.obs",
            ["120"],
        ),
        (
            "Multi-File Module Resolution",
            EXAMPLES_DIR / "multifile" / "main_project.obs",
            ["Layer output: 30", "Cube output: 27"],
        ),
    ]

    for label, path, expected_lines in positive_programs:
        chk = run_cmd(obs_bin, ["check", str(path)])
        if chk.returncode != 0:
            raise AssertionError(f"[{label}] obs-native check failed on {path}:\n{chk.stdout}\n{chk.stderr}")
        run_res = run_cmd(obs_bin, ["run", str(path)])
        if run_res.returncode != 0:
            raise AssertionError(f"[{label}] obs-native run failed on {path}:\n{run_res.stdout}\n{run_res.stderr}")
        assert_contains(label, run_res.stdout, expected_lines)
        print(f"  [PASS] {label} ({path.name})")

    # 3. Verify OBIR generation, serialization, validation, and execution roundtrip
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        for name in ("v1_showcase.obs", "factorial.obs", "hello.obs"):
            src_file = EXAMPLES_DIR / name
            obir_file = tmp_path / f"{src_file.stem}.obir"
            bld = run_cmd(obs_bin, ["build", str(src_file), "-o", str(obir_file)])
            if bld.returncode != 0 or not obir_file.is_file():
                raise AssertionError(f"Failed building OBIR for {name}: {bld.stderr}")
            chk_ir = run_cmd(obs_bin, ["check", str(obir_file)])
            if chk_ir.returncode != 0:
                raise AssertionError(f"Failed validating generated OBIR for {name}: {chk_ir.stderr}")
            out_src = run_cmd(obs_bin, ["run", str(src_file)]).stdout.strip()
            out_ir = run_cmd(obs_bin, ["run", str(obir_file)]).stdout.strip()
            if out_src != out_ir:
                raise AssertionError(f"OBIR execution mismatch for {name}:\nsrc={out_src!r}\nir={out_ir!r}")
        print("  [PASS] OBIR generation, validation, and deterministic execution roundtrip")

        # 4. Verify v0.1 -> v1.0 syntax migration tool (`obs-native migrate`)
        mig = run_cmd(obs_bin, ["migrate", str(EXAMPLES_DIR / "hello.obs")])
        if mig.returncode != 0:
            raise AssertionError(f"obs-native migrate failed: {mig.stderr}")
        assert_contains("migrate", mig.stdout, ["action main()", "store name: String", 'show("Welcome to " + name)'])
        migrated_file = tmp_path / "migrated_hello.obs"
        migrated_file.write_text(mig.stdout, encoding="utf-8")
        mig_run = run_cmd(obs_bin, ["run", str(migrated_file)])
        if mig_run.returncode != 0 or "Welcome to OBSTACLE" not in mig_run.stdout:
            raise AssertionError(f"Migrated v1.0 program failed to run: {mig_run.stderr}")
        print("  [PASS] Legacy v0.1 -> v1.0 syntax migration and execution")

        # 5. Verify negative compile-time and runtime rejections (must fail with non-zero exit code)
        negative_cases: list[tuple[str, list[str], str]] = [
            (
                "Static Type Error Rejection",
                ["check", str(EXAMPLES_DIR / "err_type_mismatch.obs")],
                "Type mismatch in declaration of 'age'",
            ),
            (
                "Undefined Variable Rejection",
                ["check", str(EXAMPLES_DIR / "err_undefined_var.obs")],
                "Undefined identifier 'undeclared_variable'",
            ),
            (
                "Invalid Syntax Rejection",
                ["check", str(EXAMPLES_DIR / "err_invalid_syntax.obs")],
                "Expected ')'",
            ),
            (
                "Runtime Division-by-Zero Trap in C++20 OBIR VM",
                ["run", str(EXAMPLES_DIR / "err_runtime_div_zero.obs")],
                "Division by zero",
            ),
        ]

        # Also test v1.0 immutable `store` mutation rejection and use-after-`release` rejection
        imm_err_file = tmp_path / "err_store_mutation.obs"
        imm_err_file.write_text('store x: Int32 = 10\nchange x = 20\n', encoding="utf-8")
        negative_cases.append((
            "v1.0 Immutable 'store' Reassignment Rejection",
            ["check", str(imm_err_file)],
            "Cannot mutate immutable variable 'x'",
        ))

        rel_err_file = tmp_path / "err_use_after_release.obs"
        rel_err_file.write_text('store buf = "mesh"\nrelease buf\nshow(buf)\n', encoding="utf-8")
        negative_cases.append((
            "v1.0 Use-After-Release Ownership Rejection",
            ["check", str(rel_err_file)],
            "released",
        ))

        for label, cmd_args, expected_diag in negative_cases:
            neg_res = run_cmd(obs_bin, cmd_args)
            combined = f"{neg_res.stdout}\n{neg_res.stderr}"
            if neg_res.returncode == 0:
                raise AssertionError(f"[{label}] Expected non-zero exit code, but succeeded:\n{combined}")
            if expected_diag not in combined:
                raise AssertionError(
                    f"[{label}] Expected diagnostic containing {expected_diag!r}, but got:\n{combined}"
                )
            print(f"  [PASS] {label}")

    print("[PASS] Stage F native end-to-end language verification completed (100% checks passed).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
