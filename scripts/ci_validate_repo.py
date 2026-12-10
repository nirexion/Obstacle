#!/usr/bin/env python3
"""
OBSTACLE CI — Stage A: Repository & Specification Validation
Verifies required repository structure, official language specifications,
native C++20/Rust compiler sources, stdlib modules, and GitHub Actions YAML files.
"""

from __future__ import annotations
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

REQUIRED_FILES = [
    "package.json",
    "package-lock.json",
    "tsconfig.json",
    "server.ts",
    "scripts/install.sh",
    ".github/workflows/ci.yml",
    ".github/workflows/release.yml",
    ".github/workflows/android-apk.yml",
    "Obstacle/pyproject.toml",
    "Obstacle/requirements.txt",
    "Obstacle/install_obstacle.py",
    "Obstacle/SPECIFICATION_V1.md",
    "Obstacle/ARCHITECTURE_GENERATION_1.md",
    "Obstacle/NATIVE_FOUNDATION_GUIDE.md",
    "Obstacle/examples/v1_showcase.obs",
    "Obstacle/examples/agi_world_simulation.obs",
    "Obstacle/examples/hello.obs",
    "Obstacle/examples/factorial.obs",
    "Obstacle/examples/loops.obs",
    "Obstacle/examples/multifile/main_project.obs",
    "Obstacle/examples/multifile/math_utils.obs",
    "Obstacle/native/CMakeLists.txt",
    "Obstacle/native/include/obstacle_abi.h",
    "Obstacle/native/cpp-runtime/CMakeLists.txt",
    "Obstacle/native/cpp-runtime/include/obstacle_vm.hpp",
    "Obstacle/native/cpp-runtime/src/vm.cpp",
    "Obstacle/native/cpp-runtime/tests/test_cpp_vm.cpp",
    "Obstacle/native/rust-compiler/Cargo.toml",
    "Obstacle/native/rust-compiler/build.rs",
    "Obstacle/native/rust-compiler/src/lib.rs",
    "Obstacle/native/rust-compiler/src/main.rs",
    "Obstacle/native/rust-compiler/src/lexer.rs",
    "Obstacle/native/rust-compiler/src/parser.rs",
    "Obstacle/native/rust-compiler/src/ast.rs",
    "Obstacle/native/rust-compiler/src/semantic.rs",
    "Obstacle/native/rust-compiler/src/obir.rs",
    "Obstacle/native/rust-compiler/src/formatter.rs",
    "Obstacle/native/rust-compiler/src/c_abi.rs",
    "Obstacle/editors/vscode/package.json",
    "Obstacle/editors/vscode/tsconfig.json",
    "Obstacle/editors/vscode/src/extension.ts",
    "Obstacle/android-ide/settings.gradle",
    "Obstacle/android-ide/gradle.properties",
    "Obstacle/android-ide/build.gradle",
    "Obstacle/android-ide/app/build.gradle",
    "Obstacle/android-ide/app/proguard-rules.pro",
    "Obstacle/android-ide/app/src/main/AndroidManifest.xml",
    "Obstacle/android-ide/app/src/main/java/com/nirexion/obstacle/ide/MainActivity.java",
    "Obstacle/android-ide/app/src/main/res/values/strings.xml",
    "Obstacle/android-ide/app/src/main/res/values/themes.xml",
    "Obstacle/android-ide/app/src/main/res/drawable/ic_launcher.xml",
]

REQUIRED_STDLIB_MODULES = [
    "core", "math", "collections", "io", "ai", "neural", "agents", "game",
    "ecs", "scene", "simulation", "physics", "graphics", "animation", "audio",
    "memory", "reasoning", "multimodal", "network",
]


def validate_workflow_yaml(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if "\t" in text:
        raise AssertionError(f"Workflow file {path} contains tab characters")
    for required_key in ("name:", "on:", "jobs:"):
        if required_key not in text:
            raise AssertionError(f"Workflow file {path} missing required top-level key '{required_key}'")
    # If PyYAML is installed, parse full structure
    try:
        import yaml  # type: ignore
        parsed = yaml.safe_load(text)
        if not isinstance(parsed, dict) or "jobs" not in parsed:
            raise AssertionError(f"Workflow file {path} did not parse to a valid mapping with 'jobs'")
    except ImportError:
        pass


def main() -> int:
    import xml.etree.ElementTree as ET

    print("==> [Stage A] Validating OBSTACLE repository structure & specifications...")
    missing: list[str] = []
    for rel in REQUIRED_FILES:
        p = REPO_ROOT / rel
        if not p.is_file() or p.stat().st_size == 0:
            missing.append(rel)

    if missing:
        print(f"[FAIL] Missing or empty required files: {missing}", file=sys.stderr)
        return 1

    stdlib_dir = REPO_ROOT / "Obstacle" / "stdlib"
    for mod in REQUIRED_STDLIB_MODULES:
        mod_file = stdlib_dir / f"{mod}.obs"
        if not mod_file.is_file():
            print(f"[FAIL] Missing stdlib module: Obstacle/stdlib/{mod}.obs", file=sys.stderr)
            return 1

    # Verify SPECIFICATION_V1.md contains required sections
    spec_text = (REPO_ROOT / "Obstacle" / "SPECIFICATION_V1.md").read_text(encoding="utf-8")
    for marker in ("EBNF", "store", "change", "seal", "action", "when", "attempt", "own", "borrow", "network", "entity"):
        if marker not in spec_text:
            print(f"[FAIL] Obstacle/SPECIFICATION_V1.md missing required marker '{marker}'", file=sys.stderr)
            return 1

    # Validate package.json & VS Code package.json JSON syntax
    json.loads((REPO_ROOT / "package.json").read_text(encoding="utf-8"))
    json.loads((REPO_ROOT / "Obstacle" / "editors" / "vscode" / "package.json").read_text(encoding="utf-8"))

    # Validate Android XML resources
    for xml_rel in (
        "Obstacle/android-ide/app/src/main/AndroidManifest.xml",
        "Obstacle/android-ide/app/src/main/res/values/strings.xml",
        "Obstacle/android-ide/app/src/main/res/values/themes.xml",
        "Obstacle/android-ide/app/src/main/res/drawable/ic_launcher.xml",
    ):
        ET.parse(REPO_ROOT / xml_rel)

    # Validate workflow YAML files
    for wf in (".github/workflows/ci.yml", ".github/workflows/release.yml", ".github/workflows/android-apk.yml"):
        validate_workflow_yaml(REPO_ROOT / wf)

    print(f"[PASS] Stage A validated {len(REQUIRED_FILES)} required files, {len(REQUIRED_STDLIB_MODULES)} stdlib modules, Android XMLs, and workflow YAML syntax.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
