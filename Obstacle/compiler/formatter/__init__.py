"""Canonical AST-backed source formatter for OBSTACLE (.obs)."""

from compiler.formatter.formatter import ObstacleFormatter, check_formatted, format_source

__all__ = ["ObstacleFormatter", "format_source", "check_formatted"]
