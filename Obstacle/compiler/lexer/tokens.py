"""Token types, keyword tables, and Token data structure for the OBSTACLE lexer."""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict


class TokenType(str, Enum):
    # Structure & Block Boundary Tokens
    NEWLINE = "NEWLINE"
    INDENT = "INDENT"
    DEDENT = "DEDENT"
    EOF = "EOF"

    # Identifiers & Literals
    IDENTIFIER = "IDENTIFIER"
    TYPE_IDENTIFIER = "TYPE_IDENTIFIER"
    INT_LITERAL = "INT_LITERAL"
    FLOAT_LITERAL = "FLOAT_LITERAL"
    STRING_LITERAL = "STRING_LITERAL"
    BOOL_LITERAL = "BOOL_LITERAL"

    # Declaration & Control Flow Keywords
    MODULE = "MODULE"
    IMPORT = "IMPORT"
    FN = "FN"
    LET = "LET"
    MUT = "MUT"
    TYPE = "TYPE"
    STRUCT = "STRUCT"
    ENUM = "ENUM"
    TRAIT = "TRAIT"
    IF = "IF"
    ELIF = "ELIF"
    ELSE = "ELSE"
    FOR = "FOR"
    IN = "IN"
    WHILE = "WHILE"
    RETURN = "RETURN"
    BREAK = "BREAK"
    CONTINUE = "CONTINUE"
    MATCH = "MATCH"

    # Logical & AI Keywords
    AND = "AND"
    OR = "OR"
    NOT = "NOT"
    ASYNC = "ASYNC"
    AWAIT = "AWAIT"
    TENSOR = "TENSOR"
    GRAD = "GRAD"

    # Arithmetic & Matrix Operators
    PLUS = "PLUS"                # +
    MINUS = "MINUS"              # -
    STAR = "STAR"                # *
    SLASH = "SLASH"              # /
    PERCENT = "PERCENT"          # %
    POWER = "POWER"              # **
    AT = "AT"                    # @

    # Comparison Operators
    EQ = "EQ"                    # ==
    NEQ = "NEQ"                  # !=
    LT = "LT"                    # <
    LTE = "LTE"                  # <=
    GT = "GT"                    # >
    GTE = "GTE"                  # >=

    # Assignment & Arrow Operators
    ASSIGN = "ASSIGN"            # =
    PLUS_ASSIGN = "PLUS_ASSIGN"  # +=
    MINUS_ASSIGN = "MINUS_ASSIGN"# -=
    STAR_ASSIGN = "STAR_ASSIGN"  # *=
    SLASH_ASSIGN = "SLASH_ASSIGN"# /=
    ARROW = "ARROW"              # ->

    # Delimiters & Punctuation
    COLON = "COLON"              # :
    COMMA = "COMMA"              # ,
    DOT = "DOT"                  # .
    LPAREN = "LPAREN"            # (
    RPAREN = "RPAREN"            # )
    LBRACKET = "LBRACKET"        # [
    RBRACKET = "RBRACKET"        # ]
    LBRACE = "LBRACE"            # {
    RBRACE = "RBRACE"            # }


KEYWORDS: Dict[str, TokenType] = {
    "module": TokenType.MODULE,
    "import": TokenType.IMPORT,
    "fn": TokenType.FN,
    "let": TokenType.LET,
    "mut": TokenType.MUT,
    "type": TokenType.TYPE,
    "struct": TokenType.STRUCT,
    "enum": TokenType.ENUM,
    "trait": TokenType.TRAIT,
    "if": TokenType.IF,
    "elif": TokenType.ELIF,
    "else": TokenType.ELSE,
    "for": TokenType.FOR,
    "in": TokenType.IN,
    "while": TokenType.WHILE,
    "return": TokenType.RETURN,
    "break": TokenType.BREAK,
    "continue": TokenType.CONTINUE,
    "match": TokenType.MATCH,
    "true": TokenType.BOOL_LITERAL,
    "false": TokenType.BOOL_LITERAL,
    "and": TokenType.AND,
    "or": TokenType.OR,
    "not": TokenType.NOT,
    "async": TokenType.ASYNC,
    "await": TokenType.AWAIT,
    "tensor": TokenType.TENSOR,
    "grad": TokenType.GRAD,
}

TYPE_KEYWORDS = {
    "Int",
    "Int8",
    "Int16",
    "Int32",
    "Int64",
    "Float",
    "Float16",
    "Float32",
    "Float64",
    "Bool",
    "String",
    "Char",
    "Byte",
    "Void",
    "List",
    "Array",
    "Map",
    "Set",
    "Tuple",
    "Optional",
    "Result",
    "Tensor",
    "World",
    "Agent",
    "NPC",
    "Vec2",
    "Vec3",
    "Quat",
    "Mat4",
    "Entity",
    "Scene",
    "Simulation",
}



@dataclass(frozen=True)
class Token:
    type: TokenType
    lexeme: str
    literal: Any
    line: int
    column: int

    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "lexeme": self.lexeme,
            "literal": self.literal,
            "line": self.line,
            "column": self.column,
        }
