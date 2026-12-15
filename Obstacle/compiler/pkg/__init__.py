"""OBSTACLE Generation 3 Package Manager (`obstacle.toml` + `obstacle.lock`)."""

from compiler.pkg.manager import (
    DependencySpec,
    PackageManifest,
    PackageManager,
    discover_package_search_paths,
)

__all__ = [
    "DependencySpec",
    "PackageManifest",
    "PackageManager",
    "discover_package_search_paths",
]
