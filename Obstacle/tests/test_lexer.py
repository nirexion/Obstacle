"""Automated unit tests for the OBSTACLE Lexer (Milestone 2)."""

import unittest
from compiler.diagnostics.errors import LexError
from compiler.lexer.lexer import Lexer
from compiler.lexer.tokens import TokenType


class TestObstacleLexer(unittest.TestCase):
    def test_hello_world_tokens(self) -> None:
        source = (
            "module HelloWorld\n"
            "\n"
            "fn main() -> Void:\n"
            '    let name: String = "OBSTACLE"\n'
            '    print("Welcome to " + name)\n'
            "\n"
            "main()\n"
        )
        tokens = Lexer(source, filename="hello.obs").tokenize()
        types = [t.type for t in tokens]
        expected = [
            TokenType.MODULE,
            TokenType.IDENTIFIER,
            TokenType.NEWLINE,
            TokenType.FN,
            TokenType.IDENTIFIER,
            TokenType.LPAREN,
            TokenType.RPAREN,
            TokenType.ARROW,
            TokenType.TYPE_IDENTIFIER,
            TokenType.COLON,
            TokenType.NEWLINE,
            TokenType.INDENT,
            TokenType.LET,
            TokenType.IDENTIFIER,
            TokenType.COLON,
            TokenType.TYPE_IDENTIFIER,
            TokenType.ASSIGN,
            TokenType.STRING_LITERAL,
            TokenType.NEWLINE,
            TokenType.IDENTIFIER,
            TokenType.LPAREN,
            TokenType.STRING_LITERAL,
            TokenType.PLUS,
            TokenType.IDENTIFIER,
            TokenType.RPAREN,
            TokenType.NEWLINE,
            TokenType.DEDENT,
            TokenType.IDENTIFIER,
            TokenType.LPAREN,
            TokenType.RPAREN,
            TokenType.NEWLINE,
            TokenType.EOF,
        ]
        self.assertEqual(types, expected)

    def test_keywords_and_type_identifiers(self) -> None:
        source = "let mut fn if elif else for in while return type tensor grad Int Float64 Bool String Void Tensor"
        tokens = Lexer(source).tokenize()
        non_structural = [t for t in tokens if t.type not in (TokenType.NEWLINE, TokenType.EOF)]
        self.assertEqual(
            [t.type for t in non_structural],
            [
                TokenType.LET,
                TokenType.MUT,
                TokenType.FN,
                TokenType.IF,
                TokenType.ELIF,
                TokenType.ELSE,
                TokenType.FOR,
                TokenType.IN,
                TokenType.WHILE,
                TokenType.RETURN,
                TokenType.TYPE,
                TokenType.TENSOR,
                TokenType.GRAD,
                TokenType.TYPE_IDENTIFIER,
                TokenType.TYPE_IDENTIFIER,
                TokenType.TYPE_IDENTIFIER,
                TokenType.TYPE_IDENTIFIER,
                TokenType.TYPE_IDENTIFIER,
                TokenType.TYPE_IDENTIFIER,
            ],
        )

    def test_integer_and_float_literals(self) -> None:
        source = "42 1_000_000 3.14159 2.5e-3 10E4"
        tokens = Lexer(source).tokenize()
        literals = [(t.type, t.literal) for t in tokens if t.type in (TokenType.INT_LITERAL, TokenType.FLOAT_LITERAL)]
        self.assertEqual(
            literals,
            [
                (TokenType.INT_LITERAL, 42),
                (TokenType.INT_LITERAL, 1000000),
                (TokenType.FLOAT_LITERAL, 3.14159),
                (TokenType.FLOAT_LITERAL, 0.0025),
                (TokenType.FLOAT_LITERAL, 100000.0),
            ],
        )

    def test_string_literals_and_escapes(self) -> None:
        source = r'"OBSTACLE\nLine2\t\"Quoted\""'
        tokens = Lexer(source).tokenize()
        self.assertEqual(tokens[0].type, TokenType.STRING_LITERAL)
        self.assertEqual(tokens[0].literal, 'OBSTACLE\nLine2\t"Quoted"')

    def test_boolean_literals(self) -> None:
        source = "true false"
        tokens = Lexer(source).tokenize()
        self.assertEqual(tokens[0].type, TokenType.BOOL_LITERAL)
        self.assertIs(tokens[0].literal, True)
        self.assertEqual(tokens[1].type, TokenType.BOOL_LITERAL)
        self.assertIs(tokens[1].literal, False)

    def test_operators_and_delimiters(self) -> None:
        source = "+ - * / % ** @ == != < <= > >= = += -= *= /= -> : , ."
        tokens = Lexer(source).tokenize()
        non_structural = [t.type for t in tokens if t.type not in (TokenType.NEWLINE, TokenType.EOF)]
        self.assertEqual(
            non_structural,
            [
                TokenType.PLUS,
                TokenType.MINUS,
                TokenType.STAR,
                TokenType.SLASH,
                TokenType.PERCENT,
                TokenType.POWER,
                TokenType.AT,
                TokenType.EQ,
                TokenType.NEQ,
                TokenType.LT,
                TokenType.LTE,
                TokenType.GT,
                TokenType.GTE,
                TokenType.ASSIGN,
                TokenType.PLUS_ASSIGN,
                TokenType.MINUS_ASSIGN,
                TokenType.STAR_ASSIGN,
                TokenType.SLASH_ASSIGN,
                TokenType.ARROW,
                TokenType.COLON,
                TokenType.COMMA,
                TokenType.DOT,
            ],
        )

    def test_nested_indentation_and_comments(self) -> None:
        source = (
            "# Leading comment\n"
            "if a:\n"
            "    # Inside outer block\n"
            "    if b:\n"
            "        x = 1\n"
            "    y = 2\n"
            "z = 3\n"
        )
        tokens = Lexer(source).tokenize()
        indent_events = [t.type for t in tokens if t.type in (TokenType.INDENT, TokenType.DEDENT)]
        self.assertEqual(
            indent_events,
            [
                TokenType.INDENT,
                TokenType.INDENT,
                TokenType.DEDENT,
                TokenType.DEDENT,
            ],
        )

    def test_multiline_bracket_suppression(self) -> None:
        source = "let items: List[Int] = [\n    1,\n    2,\n    3\n]\n"
        tokens = Lexer(source).tokenize()
        types = [t.type for t in tokens]
        self.assertNotIn(TokenType.INDENT, types)
        self.assertNotIn(TokenType.DEDENT, types)

    def test_source_line_and_column_tracking(self) -> None:
        source = "let x: Int = 10\nmut score: Int = 100"
        tokens = Lexer(source).tokenize()
        mut_tok = next(t for t in tokens if t.type == TokenType.MUT)
        score_tok = next(t for t in tokens if t.lexeme == "score")
        self.assertEqual((mut_tok.line, mut_tok.column), (2, 1))
        self.assertEqual((score_tok.line, score_tok.column), (2, 5))

    def test_error_unterminated_string(self) -> None:
        with self.assertRaises(LexError) as ctx:
            Lexer('let name: String = "unclosed\n').tokenize()
        self.assertIn("Unterminated string literal", str(ctx.exception))

    def test_error_inconsistent_indentation(self) -> None:
        source = "if true:\n    let a: Int = 1\n  let b: Int = 2\n"
        with self.assertRaises(LexError) as ctx:
            Lexer(source).tokenize()
        self.assertIn("Inconsistent indentation", str(ctx.exception))

    def test_error_unexpected_character(self) -> None:
        with self.assertRaises(LexError) as ctx:
            Lexer("let a: Int = $100").tokenize()
        self.assertIn("Unexpected character '$'", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
