"""Structured diagnostics and source-tracked error exceptions for OBSTACLE."""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class SourceLocation:
    line: int
    column: int
    filename: str = "<input>"


class ObstacleError(Exception):
    """Base class for all OBSTACLE compiler and runtime diagnostics."""

    stage: str = "Compiler"

    def __init__(
        self,
        message: str,
        line: int = 1,
        column: int = 1,
        source_line: Optional[str] = None,
        filename: str = "<input>",
    ) -> None:
        self.message = message
        self.line = line
        self.column = column
        self.source_line = source_line
        self.filename = filename
        super().__init__(self.format_diagnostic())

    def format_diagnostic(self) -> str:
        header = f"[{self.stage}Error] {self.filename}:{self.line}:{self.column}: {self.message}"
        if self.source_line is not None:
            caret_offset = max(0, self.column - 1)
            pointer = " " * caret_offset + "^"
            return f"{header}\n    {self.source_line}\n    {pointer}"
        return header

    def to_dict(self) -> dict:
        return {
            "stage": self.stage,
            "message": self.message,
            "line": self.line,
            "column": self.column,
            "source_line": self.source_line,
            "filename": self.filename,
            "formatted": self.format_diagnostic(),
        }


class LexError(ObstacleError):
    stage = "Lex"


class ParseError(ObstacleError):
    stage = "Parse"


class SemanticError(ObstacleError):
    stage = "Semantic"


class OBIRValidationError(ObstacleError):
    stage = "OBIR"


class ObstacleRuntimeError(ObstacleError):
    stage = "Runtime"
