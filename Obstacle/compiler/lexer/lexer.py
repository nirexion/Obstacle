"""Full indentation-aware lexical scanner for the OBSTACLE (.obs) programming language."""

from typing import List, Optional
from compiler.diagnostics.errors import LexError
from compiler.lexer.tokens import Token, TokenType, KEYWORDS, TYPE_KEYWORDS


class Lexer:
    """
    Converts raw OBSTACLE (.obs) source text into a stream of Tokens.
    Tracks line and 1-based column indices, processes indentation stacks into
    INDENT/DEDENT tokens, and suppresses NEWLINE/INDENT/DEDENT inside nested
    parentheses, brackets, or braces.
    """

    def __init__(self, source: str, filename: str = "<input>") -> None:
        self.source = source.replace("\r\n", "\n").replace("\r", "\n")
        self.filename = filename
        self.lines = self.source.split("\n")
        self.length = len(self.source)
        self.pos = 0
        self.line = 1
        self.column = 1
        self.indent_stack: List[int] = [0]
        self.bracket_depth = 0
        self.at_line_start = True
        self.tokens: List[Token] = []

    def _source_line(self, line_num: int) -> Optional[str]:
        if 1 <= line_num <= len(self.lines):
            return self.lines[line_num - 1]
        return None

    def _peek(self, offset: int = 0) -> str:
        idx = self.pos + offset
        if idx >= self.length:
            return "\0"
        return self.source[idx]

    def _advance(self) -> str:
        ch = self._peek()
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.column = 1
        else:
            self.column += 1
        return ch

    def _emit(
        self,
        token_type: TokenType,
        lexeme: str,
        literal: object = None,
        line: Optional[int] = None,
        column: Optional[int] = None,
    ) -> None:
        self.tokens.append(
            Token(
                type=token_type,
                lexeme=lexeme,
                literal=literal,
                line=line if line is not None else self.line,
                column=column if column is not None else self.column,
            )
        )

    def tokenize(self) -> List[Token]:
        while self.pos < self.length:
            if self.at_line_start:
                self._handle_line_start()
                if self.pos >= self.length:
                    break
                if self.at_line_start:
                    continue

            ch = self._peek()

            # Horizontal whitespace inside line
            if ch in (" ", "\t"):
                if ch == "\t":
                    raise LexError(
                        "Tabs are not permitted for indentation or spacing in OBSTACLE; use spaces",
                        line=self.line,
                        column=self.column,
                        source_line=self._source_line(self.line),
                        filename=self.filename,
                    )
                self._advance()
                continue

            # Comment to end of line
            if ch == "#":
                while self._peek() not in ("\n", "\0"):
                    self._advance()
                continue

            # End of line
            if ch == "\n":
                line_num = self.line
                col_num = self.column
                self._advance()
                if self.bracket_depth == 0:
                    if self.tokens and self.tokens[-1].type not in (
                        TokenType.NEWLINE,
                        TokenType.INDENT,
                        TokenType.DEDENT,
                    ):
                        self._emit(TokenType.NEWLINE, "\\n", None, line_num, col_num)
                    self.at_line_start = True
                continue

            # String literal
            if ch == '"':
                self._scan_string()
                continue

            # Numeric literal
            if ch.isdigit():
                self._scan_number()
                continue

            # Identifier or keyword
            if ch.isalpha() or ch == "_":
                self._scan_identifier()
                continue

            # Operators and punctuation
            self._scan_operator_or_delimiter()

        if self.tokens and self.tokens[-1].type not in (
            TokenType.NEWLINE,
            TokenType.INDENT,
            TokenType.DEDENT,
        ):
            self._emit(TokenType.NEWLINE, "\\n", None, self.line, self.column)

        # Unwind remaining open indentation levels before EOF
        while len(self.indent_stack) > 1:
            self.indent_stack.pop()
            self._emit(TokenType.DEDENT, "<DEDENT>", None, self.line, 1)

        self._emit(TokenType.EOF, "", None, self.line, self.column)
        return self.tokens

    def _handle_line_start(self) -> None:
        """Measures leading spaces at the start of a logical line and emits INDENT/DEDENT."""
        indent_count = 0
        line_num = self.line
        while self._peek() == " ":
            indent_count += 1
            self._advance()

        if self._peek() == "\t":
            raise LexError(
                "Tab characters are not allowed in indentation; use 4 spaces per block level",
                line=self.line,
                column=self.column,
                source_line=self._source_line(self.line),
                filename=self.filename,
            )

        # If this line is blank or comment-only, skip without altering indentation stack
        if self._peek() == "#":
            while self._peek() not in ("\n", "\0"):
                self._advance()

        if self._peek() == "\n":
            self._advance()
            self.at_line_start = True
            return

        if self._peek() == "\0":
            self.at_line_start = False
            return

        self.at_line_start = False

        if self.bracket_depth > 0:
            return

        current_indent = self.indent_stack[-1]
        if indent_count > current_indent:
            self.indent_stack.append(indent_count)
            self._emit(TokenType.INDENT, "<INDENT>", indent_count, line_num, 1)
        elif indent_count < current_indent:
            while len(self.indent_stack) > 1 and self.indent_stack[-1] > indent_count:
                self.indent_stack.pop()
                self._emit(TokenType.DEDENT, "<DEDENT>", indent_count, line_num, 1)
            if self.indent_stack[-1] != indent_count:
                raise LexError(
                    f"Inconsistent indentation: column {indent_count} does not match any outer indentation level {self.indent_stack}",
                    line=line_num,
                    column=indent_count + 1,
                    source_line=self._source_line(line_num),
                    filename=self.filename,
                )

    def _scan_string(self) -> None:
        start_line = self.line
        start_col = self.column
        self._advance()  # Consume opening '"'
        chars: List[str] = []

        while True:
            ch = self._peek()
            if ch == "\0" or ch == "\n":
                raise LexError(
                    "Unterminated string literal",
                    line=start_line,
                    column=start_col,
                    source_line=self._source_line(start_line),
                    filename=self.filename,
                )
            if ch == '"':
                self._advance()
                break
            if ch == "\\":
                self._advance()
                esc = self._peek()
                escape_map = {
                    "n": "\n",
                    "t": "\t",
                    "r": "\r",
                    '"': '"',
                    "\\": "\\",
                    "0": "\0",
                }
                if esc not in escape_map:
                    raise LexError(
                        f"Invalid string escape sequence '\\{esc}'",
                        line=self.line,
                        column=self.column,
                        source_line=self._source_line(self.line),
                        filename=self.filename,
                    )
                chars.append(escape_map[esc])
                self._advance()
            else:
                chars.append(self._advance())

        value = "".join(chars)
        lexeme = f'"{value}"'
        self._emit(TokenType.STRING_LITERAL, lexeme, value, start_line, start_col)

    def _scan_number(self) -> None:
        start_line = self.line
        start_col = self.column
        start_pos = self.pos
        is_float = False

        while self._peek().isdigit() or self._peek() == "_":
            self._advance()

        if self._peek() == "." and self._peek(1).isdigit():
            is_float = True
            self._advance()  # Consume '.'
            while self._peek().isdigit() or self._peek() == "_":
                self._advance()

        if self._peek() in ("e", "E"):
            is_float = True
            self._advance()
            if self._peek() in ("+", "-"):
                self._advance()
            if not self._peek().isdigit():
                raise LexError(
                    "Malformed scientific notation in numeric literal",
                    line=start_line,
                    column=self.column,
                    source_line=self._source_line(start_line),
                    filename=self.filename,
                )
            while self._peek().isdigit() or self._peek() == "_":
                self._advance()

        raw = self.source[start_pos : self.pos]
        clean = raw.replace("_", "")
        if is_float:
            self._emit(TokenType.FLOAT_LITERAL, raw, float(clean), start_line, start_col)
        else:
            self._emit(TokenType.INT_LITERAL, raw, int(clean), start_line, start_col)

    def _scan_identifier(self) -> None:
        start_line = self.line
        start_col = self.column
        start_pos = self.pos

        while self._peek().isalnum() or self._peek() == "_":
            self._advance()

        lexeme = self.source[start_pos : self.pos]
        if lexeme in KEYWORDS:
            token_type = KEYWORDS[lexeme]
            literal = True if lexeme == "true" else (False if lexeme == "false" else None)
            self._emit(token_type, lexeme, literal, start_line, start_col)
        elif lexeme in TYPE_KEYWORDS:
            self._emit(TokenType.TYPE_IDENTIFIER, lexeme, lexeme, start_line, start_col)
        else:
            self._emit(TokenType.IDENTIFIER, lexeme, lexeme, start_line, start_col)

    def _scan_operator_or_delimiter(self) -> None:
        start_line = self.line
        start_col = self.column
        ch = self._advance()
        nxt = self._peek()

        # Three-character inclusive range operator '..='
        if ch == "." and nxt == "." and self._peek(1) == "=":
            self._advance()
            self._advance()
            self._emit(TokenType.DOT_DOT_EQ, "..=", None, start_line, start_col)
            return

        # Two-character operators
        two_char = ch + nxt
        two_char_map = {
            "->": TokenType.ARROW,
            "=>": TokenType.FAT_ARROW,
            "..": TokenType.DOT_DOT,
            "==": TokenType.EQ,
            "!=": TokenType.NEQ,
            "<=": TokenType.LTE,
            ">=": TokenType.GTE,
            "+=": TokenType.PLUS_ASSIGN,
            "-=": TokenType.MINUS_ASSIGN,
            "*=": TokenType.STAR_ASSIGN,
            "/=": TokenType.SLASH_ASSIGN,
            "**": TokenType.POWER,
        }
        if two_char in two_char_map:
            self._advance()
            self._emit(two_char_map[two_char], two_char, None, start_line, start_col)
            return

        single_char_map = {
            "+": TokenType.PLUS,
            "-": TokenType.MINUS,
            "*": TokenType.STAR,
            "/": TokenType.SLASH,
            "%": TokenType.PERCENT,
            "@": TokenType.AT,
            "<": TokenType.LT,
            ">": TokenType.GT,
            "=": TokenType.ASSIGN,
            ":": TokenType.COLON,
            ",": TokenType.COMMA,
            ".": TokenType.DOT,
            "?": TokenType.QUESTION,
            "(": TokenType.LPAREN,
            ")": TokenType.RPAREN,
            "[": TokenType.LBRACKET,
            "]": TokenType.RBRACKET,
            "{": TokenType.LBRACE,
            "}": TokenType.RBRACE,
        }

        if ch in single_char_map:
            if ch in ("(", "[", "{"):
                self.bracket_depth += 1
            elif ch in (")", "]", "}"):
                self.bracket_depth = max(0, self.bracket_depth - 1)
            self._emit(single_char_map[ch], ch, None, start_line, start_col)
            return

        raise LexError(
            f"Unexpected character '{ch}'",
            line=start_line,
            column=start_col,
            source_line=self._source_line(start_line),
            filename=self.filename,
            suggestion="Remove the unsupported character or check string quotes/operators.",
        )
