"""Diagnostics and error reporting subsystem for OBSTACLE."""

from .errors import (
    ObstacleError,
    LexError,
    ParseError,
    SemanticError,
    ObstacleRuntimeError,
    SourceLocation,
)

__all__ = [
    "ObstacleError",
    "LexError",
    "ParseError",
    "SemanticError",
    "ObstacleRuntimeError",
    "SourceLocation",
]
