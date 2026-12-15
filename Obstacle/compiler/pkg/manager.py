"""
OBSTACLE Package Manager (`obs pkg`) — Real Manifest, Lockfile & Dependency Resolver.

Manages:
  - `obstacle.toml`: Project metadata and dependency declarations (`path` / `version`)
  - `.obstacle/packages/<name>/`: Materialized local dependency tree auto-discovered by ModuleResolver
  - `obstacle.lock`: Deterministic SHA-256 integrity lockfile over all `.obs` sources in each package
"""

from __future__ import annotations
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import shutil
from typing import Dict, List, Optional, Tuple

try:
    import tomllib  # Python 3.11+
except ImportError:  # pragma: no cover
    tomllib = None  # type: ignore

from compiler.diagnostics.errors import ObstacleError


MANIFEST_FILENAME = "obstacle.toml"
LOCK_FILENAME = "obstacle.lock"
PACKAGES_SUBDIR = os.path.join(".obstacle", "packages")


@dataclass
class DependencySpec:
    name: str
    path: str
    version: str = "0.1.0"

    def to_dict(self) -> dict:
        return {"name": self.name, "path": self.path, "version": self.version}


@dataclass
class PackageManifest:
    name: str
    version: str = "0.1.0"
    entry: str = "src/main.obs"
    dependencies: Dict[str, DependencySpec] = field(default_factory=dict)

    def to_toml(self) -> str:
        lines = [
            "[package]",
            f'name = "{self.name}"',
            f'version = "{self.version}"',
            f'entry = "{self.entry}"',
            "",
            "[dependencies]",
        ]
        for dep_name in sorted(self.dependencies.keys()):
            dep = self.dependencies[dep_name]
            clean_path = dep.path.replace("\\", "/")
            lines.append(f'{dep_name} = {{ path = "{clean_path}", version = "{dep.version}" }}')
        return "\n".join(lines) + "\n"

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "version": self.version,
            "entry": self.entry,
            "dependencies": {k: v.to_dict() for k, v in sorted(self.dependencies.items())},
        }


def _parse_toml_fallback(text: str) -> dict:
    """Minimal fallback parser for obstacle.toml if tomllib is unavailable."""
    data: dict = {"package": {}, "dependencies": {}}
    section = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            data.setdefault(section, {})
            continue
        if "=" in line and section:
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip()
            if v.startswith("{") and v.endswith("}"):
                inner = v[1:-1].strip()
                obj: dict = {}
                for part in inner.split(","):
                    if "=" in part:
                        pk, pv = part.split("=", 1)
                        obj[pk.strip()] = pv.strip().strip('"').strip("'")
                data[section][k] = obj
            else:
                data[section][k] = v.strip('"').strip("'")
    return data


def _compute_dir_sha256(directory: Path) -> Tuple[str, List[str]]:
    """Computes a deterministic SHA-256 over all .obs and obstacle.toml files inside a package directory."""
    hasher = hashlib.sha256()
    rel_files: List[str] = []
    for root, dirs, files in os.walk(directory):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "__pycache__")
        for fname in sorted(files):
            if fname.endswith(".obs") or fname == MANIFEST_FILENAME:
                full = Path(root) / fname
                rel = str(full.relative_to(directory)).replace("\\", "/")
                rel_files.append(rel)
                hasher.update(rel.encode("utf-8"))
                hasher.update(b"\0")
                hasher.update(full.read_bytes())
                hasher.update(b"\0")
    return hasher.hexdigest(), rel_files


def discover_package_search_paths(start_dir: str) -> List[str]:
    """
    Walks up from `start_dir` looking for `.obstacle/packages/` and returns all
    installed package roots and `src/` directories for ModuleResolver.
    """
    paths: List[str] = []
    curr = Path(start_dir).resolve()
    for candidate in [curr, *curr.parents]:
        pkg_root = candidate / ".obstacle" / "packages"
        if pkg_root.is_dir():
            pkg_root_str = str(pkg_root)
            if pkg_root_str not in paths:
                paths.append(pkg_root_str)
            for child in sorted(pkg_root.iterdir()):
                if child.is_dir():
                    for sub in (child, child / "src"):
                        if sub.is_dir():
                            s_str = str(sub)
                            if s_str not in paths:
                                paths.append(s_str)
            break
    return paths


class PackageManager:
    """Manages OBSTACLE project manifests, local package installation, and SHA-256 lockfiles."""

    def __init__(self, project_dir: str) -> None:
        self.project_dir = Path(project_dir).resolve()
        self.manifest_path = self.project_dir / MANIFEST_FILENAME
        self.lock_path = self.project_dir / LOCK_FILENAME
        self.packages_dir = self.project_dir / ".obstacle" / "packages"

    def init_manifest(self, name: Optional[str] = None, version: str = "0.1.0", entry: str = "src/main.obs") -> PackageManifest:
        self.project_dir.mkdir(parents=True, exist_ok=True)
        pkg_name = name or self.project_dir.name
        manifest = PackageManifest(name=pkg_name, version=version, entry=entry)
        self.manifest_path.write_text(manifest.to_toml(), encoding="utf-8")
        return manifest

    def load_manifest(self) -> PackageManifest:
        if not self.manifest_path.is_file():
            raise ObstacleError(
                f"No '{MANIFEST_FILENAME}' found in '{self.project_dir}'",
                stage="PackageManager",
                suggestion="Run 'obs new <project>' or 'obs pkg init' to create an obstacle.toml manifest.",
            )
        raw_text = self.manifest_path.read_text(encoding="utf-8")
        parsed = tomllib.loads(raw_text) if tomllib is not None else _parse_toml_fallback(raw_text)
        pkg = parsed.get("package", {})
        deps_raw = parsed.get("dependencies", {})
        deps: Dict[str, DependencySpec] = {}
        for dep_name, dep_val in deps_raw.items():
            if isinstance(dep_val, dict):
                deps[dep_name] = DependencySpec(
                    name=dep_name,
                    path=str(dep_val.get("path", "")),
                    version=str(dep_val.get("version", "0.1.0")),
                )
            elif isinstance(dep_val, str):
                deps[dep_name] = DependencySpec(name=dep_name, path=dep_val, version="0.1.0")
        return PackageManifest(
            name=str(pkg.get("name", self.project_dir.name)),
            version=str(pkg.get("version", "0.1.0")),
            entry=str(pkg.get("entry", "src/main.obs")),
            dependencies=deps,
        )

    def save_manifest(self, manifest: PackageManifest) -> None:
        self.manifest_path.write_text(manifest.to_toml(), encoding="utf-8")

    def add_dependency(self, name: str, path: str, version: str = "0.1.0") -> dict:
        if not self.manifest_path.is_file():
            self.init_manifest()
        manifest = self.load_manifest()

        src_dir = Path(path)
        if not src_dir.is_absolute():
            src_dir = (self.project_dir / src_dir).resolve()
        if not src_dir.is_dir():
            raise ObstacleError(
                f"Dependency path '{src_dir}' does not exist or is not a directory",
                stage="PackageManager",
            )

        # Read dependency version from its obstacle.toml if present
        dep_toml = src_dir / MANIFEST_FILENAME
        if dep_toml.is_file():
            dep_parsed = (
                tomllib.loads(dep_toml.read_text(encoding="utf-8"))
                if tomllib is not None
                else _parse_toml_fallback(dep_toml.read_text(encoding="utf-8"))
            )
            version = str(dep_parsed.get("package", {}).get("version", version))

        try:
            stored_path = os.path.relpath(str(src_dir), str(self.project_dir)).replace("\\", "/")
        except ValueError:
            stored_path = str(src_dir).replace("\\", "/")

        manifest.dependencies[name] = DependencySpec(name=name, path=stored_path, version=version)
        self.save_manifest(manifest)
        lock_data = self.install_packages()
        return {
            "added": name,
            "path": stored_path,
            "version": version,
            "lock": lock_data,
        }

    def remove_dependency(self, name: str) -> dict:
        manifest = self.load_manifest()
        if name not in manifest.dependencies:
            raise ObstacleError(f"Dependency '{name}' is not listed in '{MANIFEST_FILENAME}'", stage="PackageManager")
        del manifest.dependencies[name]
        self.save_manifest(manifest)
        pkg_dest = self.packages_dir / name
        if pkg_dest.exists():
            shutil.rmtree(pkg_dest)
        lock_data = self.install_packages()
        return {"removed": name, "lock": lock_data}

    def install_packages(self) -> dict:
        manifest = self.load_manifest()
        self.packages_dir.mkdir(parents=True, exist_ok=True)
        locked_packages: Dict[str, dict] = {}

        for dep_name in sorted(manifest.dependencies.keys()):
            dep = manifest.dependencies[dep_name]
            src_dir = Path(dep.path)
            if not src_dir.is_absolute():
                src_dir = (self.project_dir / src_dir).resolve()
            if not src_dir.is_dir():
                raise ObstacleError(
                    f"Cannot install dependency '{dep_name}': directory '{src_dir}' not found",
                    stage="PackageManager",
                )

            dest_dir = self.packages_dir / dep_name
            if dest_dir.exists():
                shutil.rmtree(dest_dir)
            shutil.copytree(
                src_dir,
                dest_dir,
                ignore=shutil.ignore_patterns(".obstacle", "__pycache__", ".git", "*.pyc"),
            )

            # Ensure `<dest_dir>/<dep_name>.obs` or `<dest_dir>/src/<dep_name>.obs` exists
            sha256, files = _compute_dir_sha256(dest_dir)
            locked_packages[dep_name] = {
                "version": dep.version,
                "source": dep.path,
                "sha256": sha256,
                "files": files,
            }

        lock_payload = {
            "lock_version": 1,
            "project": manifest.name,
            "packages": locked_packages,
        }
        self.lock_path.write_text(json.dumps(lock_payload, indent=2) + "\n", encoding="utf-8")
        return lock_payload

    def verify_lockfile(self) -> Tuple[bool, List[str]]:
        if not self.lock_path.is_file():
            return False, [f"Missing lockfile '{self.lock_path}' — run 'obs pkg install' first."]
        lock_data = json.loads(self.lock_path.read_text(encoding="utf-8"))
        issues: List[str] = []
        for dep_name, meta in lock_data.get("packages", {}).items():
            dest_dir = self.packages_dir / dep_name
            if not dest_dir.is_dir():
                issues.append(f"Package '{dep_name}' is missing from '.obstacle/packages/'")
                continue
            actual_sha, _ = _compute_dir_sha256(dest_dir)
            expected_sha = meta.get("sha256", "")
            if actual_sha != expected_sha:
                issues.append(
                    f"Integrity mismatch for '{dep_name}': expected {expected_sha[:12]}..., got {actual_sha[:12]}..."
                )
        return (len(issues) == 0), issues

    def list_dependencies(self) -> dict:
        manifest = self.load_manifest()
        lock_packages: dict = {}
        if self.lock_path.is_file():
            lock_packages = json.loads(self.lock_path.read_text(encoding="utf-8")).get("packages", {})
        items = []
        for dep_name in sorted(manifest.dependencies.keys()):
            dep = manifest.dependencies[dep_name]
            lock_info = lock_packages.get(dep_name, {})
            installed = (self.packages_dir / dep_name).is_dir()
            items.append(
                {
                    "name": dep.name,
                    "version": dep.version,
                    "path": dep.path,
                    "installed": installed,
                    "sha256": lock_info.get("sha256", ""),
                }
            )
        return {"project": manifest.name, "version": manifest.version, "dependencies": items}
