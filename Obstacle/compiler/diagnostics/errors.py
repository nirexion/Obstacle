"""Structured diagnostics and beginner-friendly error reporting for OBSTACLE."""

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
    default_code: str = "E000"

    def __init__(
        self,
        message: str,
        line: int = 1,
        column: int = 1,
        source_line: Optional[str] = None,
        filename: str = "<input>",
        code: Optional[str] = None,
        suggestion: Optional[str] = None,
    ) -> None:
        self.message = message
        self.line = line
        self.column = column
        self.source_line = source_line
        self.filename = filename
        self.code = code or self.default_code
        self.suggestion = suggestion
        super().__init__(self.format_diagnostic())

    def format_diagnostic(self) -> str:
        header = (
            f"[{self.stage}Error] ({self.code}) {self.filename}:{self.line}:{self.column}: "
            f"{self.message}"
        )
        parts = [header]
        if self.source_line is not None:
            caret_offset = max(0, self.column - 1)
            pointer = " " * caret_offset + "^"
            parts.append(f"    {self.source_line}")
            parts.append(f"    {pointer}")
        if self.suggestion:
            parts.append(f"Suggestion: {self.suggestion}")
        return "\n".join(parts)

    def to_dict(self) -> dict:
        data = {
            "stage": self.stage,
            "code": self.code,
            "message": self.message,
            "line": self.line,
            "column": self.column,
            "source_line": self.source_line,
            "filename": self.filename,
            "formatted": self.format_diagnostic(),
        }
        if self.suggestion:
            data["suggestion"] = self.suggestion
        return data


class LexError(ObstacleError):
    stage = "Lex"
    default_code = "E101"


class ParseError(ObstacleError):
    stage = "Parse"
    default_code = "E102"


class SemanticError(ObstacleError):
    stage = "Semantic"
    default_code = "E201"


class OBIRValidationError(ObstacleError):
    stage = "OBIR"
    default_code = "E301"


class ObstacleRuntimeError(ObstacleError):
    stage = "Runtime"
    default_code = "E401"
