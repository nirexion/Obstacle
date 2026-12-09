#!/usr/bin/env python3
"""
OBSTACLE Generation 1 (obstacle-lang v0.1.0) Self-Contained Installer & Release Builder.

Provides a zero-dependency installation procedure and PEP 427 wheel / source tarball
generator using only the Python 3.10+ standard library. Works in both full pip/venv
environments and minimal container environments where pip/setuptools are absent.
"""

from __future__ import annotations
import argparse
import base64
import hashlib
import os
import shutil
import stat
import sys
import tarfile
import zipfile
from pathlib import Path

PACKAGE_NAME = "obstacle-lang"
DIST_NAME = "obstacle_lang"
VERSION = "0.1.0"
PACKAGES = [
    "compiler",
    "compiler.diagnostics",
    "compiler.lexer",
    "compiler.parser",
    "compiler.semantic",
    "compiler.ir",
    "compiler.formatter",
    "compiler.modules",
    "runtime",
    "lsp",
    "cli",
]

METADATA_CONTENT = f"""Metadata-Version: 2.1
Name: {PACKAGE_NAME}
Version: {VERSION}
Summary: OBSTACLE Generation 1.1 Programming Language Compiler, Static Type Checker, OBIR VM, Formatter, Debugger & LSP
License: Apache-2.0
Requires-Python: >=3.10
"""

WHEEL_CONTENT = """Wheel-Version: 1.0
Generator: obstacle-install-builder (0.1.0)
Root-Is-Purelib: true
Tag: py3-none-any
"""

ENTRY_POINTS_CONTENT = """[console_scripts]
obs = cli.obs:main
"""


def _sha256_b64(data: bytes) -> str:
    digest = hashlib.sha256(data).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def collect_package_files(source_root: Path) -> list[tuple[Path, str]]:
    """Return list of (absolute_path, relative_posix_path) for package source files."""
    collected: list[tuple[Path, str]] = []
    for pkg in ("compiler", "runtime", "lsp", "cli", "stdlib", "tests", "examples", "editors"):
        pkg_dir = source_root / pkg
        if not pkg_dir.exists():
            continue
        for path in sorted(pkg_dir.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and not path.name.endswith(".pyc"):
                rel = path.relative_to(source_root).as_posix()
                collected.append((path, rel))
    return collected



def install_to_prefix(source_root: Path, prefix: Path) -> Path:
    """
    Install obstacle-lang v0.1.0 into `prefix`:
      - Packages installed under `<prefix>/lib/obstacle_lang/`
      - Dist-info metadata under `<prefix>/lib/obstacle_lang/obstacle_lang-0.1.0.dist-info/`
      - Standalone executable `<prefix>/bin/obs`
    """
    prefix = prefix.resolve()
    lib_dir = prefix / "lib" / DIST_NAME
    bin_dir = prefix / "bin"
    dist_info_dir = lib_dir / f"{DIST_NAME}-{VERSION}.dist-info"

    if lib_dir.exists():
        shutil.rmtree(lib_dir)
    lib_dir.mkdir(parents=True, exist_ok=True)
    bin_dir.mkdir(parents=True, exist_ok=True)
    dist_info_dir.mkdir(parents=True, exist_ok=True)

    record_rows: list[str] = []

    for abs_path, rel_posix in collect_package_files(source_root):
        dest = lib_dir / rel_posix
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = abs_path.read_bytes()
        dest.write_bytes(data)
        record_rows.append(f"{rel_posix},sha256={_sha256_b64(data)},{len(data)}")

    # Write dist-info files
    for name, content in (
        ("METADATA", METADATA_CONTENT),
        ("WHEEL", WHEEL_CONTENT),
        ("entry_points.txt", ENTRY_POINTS_CONTENT),
    ):
        target = dist_info_dir / name
        raw = content.encode("utf-8")
        target.write_bytes(raw)
        rel = target.relative_to(lib_dir).as_posix()
        record_rows.append(f"{rel},sha256={_sha256_b64(raw)},{len(raw)}")

    record_path = dist_info_dir / "RECORD"
    record_rel = record_path.relative_to(lib_dir).as_posix()
    record_rows.append(f"{record_rel},,")
    record_path.write_text("\n".join(record_rows) + "\n", encoding="utf-8")

    # Create self-contained `obs` CLI entry point that locates its installed lib directory
    # relative to the binary location, with zero dependence on external PYTHONPATH.
    obs_bin = bin_dir / "obs"
    obs_script = f"""#!{sys.executable}
# -*- coding: utf-8 -*-
\"\"\"OBSTACLE Programming Language CLI (obstacle-lang v{VERSION})\"\"\"
import os
import sys
from pathlib import Path

_BIN_DIR = Path(__file__).resolve().parent
_LIB_DIR = (_BIN_DIR.parent / "lib" / "{DIST_NAME}").resolve()
if str(_LIB_DIR) not in sys.path:
    sys.path.insert(0, str(_LIB_DIR))

from cli.obs import main

if __name__ == "__main__":
    sys.exit(main())
"""
    obs_bin.write_text(obs_script, encoding="utf-8")
    obs_bin.chmod(obs_bin.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return obs_bin


def build_release_artifacts(source_root: Path, output_dir: Path) -> tuple[Path, Path]:
    """
    Build standard release artifacts in `output_dir`:
      1. `obstacle-lang-0.1.0.tar.gz` (Source Distribution)
      2. `obstacle_lang-0.1.0-py3-none-any.whl` (PEP 427 Wheel)
    """
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    sdist_path = output_dir / f"{PACKAGE_NAME}-{VERSION}.tar.gz"
    wheel_path = output_dir / f"{DIST_NAME}-{VERSION}-py3-none-any.whl"

    # 1. Build source distribution (.tar.gz)
    sdist_root = f"{PACKAGE_NAME}-{VERSION}"
    with tarfile.open(sdist_path, "w:gz") as tar:
        for meta_file in ("pyproject.toml", "setup.py", "requirements.txt", "install_obstacle.py"):
            p = source_root / meta_file
            if p.exists():
                tar.add(p, arcname=f"{sdist_root}/{meta_file}")
        for doc_file in (
            "README.md",
            "LANGUAGE_SPECIFICATION.md",
            "GRAMMAR.md",
            "COMPILER_ARCHITECTURE.md",
            "OBIR_SPECIFICATION.md",
            "INSTALLATION.md",
            "CONTRIBUTING.md",
            "ROADMAP.md",
        ):
            p = source_root / doc_file
            if not p.exists():
                p = source_root.parent / doc_file
            if p.exists():
                tar.add(p, arcname=f"{sdist_root}/{doc_file}")
        for abs_path, rel_posix in collect_package_files(source_root):
            tar.add(abs_path, arcname=f"{sdist_root}/{rel_posix}")

    # 2. Build PEP 427 wheel (.whl)
    dist_info_prefix = f"{DIST_NAME}-{VERSION}.dist-info"
    record_rows: list[str] = []
    with zipfile.ZipFile(wheel_path, "w", compression=zipfile.ZIP_DEFLATED) as whl:
        for abs_path, rel_posix in collect_package_files(source_root):
            # Only include runtime packages in wheel
            if not rel_posix.startswith(("compiler/", "runtime/", "lsp/", "cli/")):
                continue
            data = abs_path.read_bytes()
            whl.writestr(rel_posix, data)
            record_rows.append(f"{rel_posix},sha256={_sha256_b64(data)},{len(data)}")

        for name, content in (
            ("METADATA", METADATA_CONTENT),
            ("WHEEL", WHEEL_CONTENT),
            ("entry_points.txt", ENTRY_POINTS_CONTENT),
        ):
            arc = f"{dist_info_prefix}/{name}"
            raw = content.encode("utf-8")
            whl.writestr(arc, raw)
            record_rows.append(f"{arc},sha256={_sha256_b64(raw)},{len(raw)}")

        record_arc = f"{dist_info_prefix}/RECORD"
        record_rows.append(f"{record_arc},,")
        whl.writestr(record_arc, ("\n".join(record_rows) + "\n").encode("utf-8"))

    normalized_sdist_path = output_dir / f"{DIST_NAME}-{VERSION}.tar.gz"
    if not normalized_sdist_path.exists():
        shutil.copy2(sdist_path, normalized_sdist_path)

    return sdist_path, wheel_path



def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="install_obstacle.py",
        description="Install obstacle-lang v0.1.0 and/or build release distributions.",
    )
    parser.add_argument(
        "--prefix",
        type=Path,
        default=Path.home() / ".local",
        help="Installation prefix directory (default: ~/.local)",
    )
    parser.add_argument(
        "--build-artifacts",
        type=Path,
        default=None,
        help="Optional directory to emit .tar.gz and .whl release artifacts",
    )
    parser.add_argument(
        "--artifacts-only",
        action="store_true",
        help="Only build release artifacts without installing to prefix",
    )
    args = parser.parse_args(argv)

    source_root = Path(__file__).resolve().parent

    if not args.artifacts_only:
        obs_bin = install_to_prefix(source_root, args.prefix)
        print(f"[obstacle-lang v{VERSION}] Installed package to: {args.prefix / 'lib' / DIST_NAME}")
        print(f"[obstacle-lang v{VERSION}] Installed CLI executable: {obs_bin}")

    if args.build_artifacts is not None:
        sdist_path, wheel_path = build_release_artifacts(source_root, args.build_artifacts)
        print(f"[obstacle-lang v{VERSION}] Built source distribution: {sdist_path}")
        print(f"[obstacle-lang v{VERSION}] Built wheel distribution:  {wheel_path}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
