"""Recursive-descent and precedence-climbing parser for the OBSTACLE language."""

from typing import List, Optional
from compiler.diagnostics.errors import ParseError
from compiler.lexer.tokens import Token, TokenType
from compiler.parser.ast_nodes import (
    ASTNode,
    Program,
    ModuleDecl,
    ImportDecl,
    Param,
    FnDecl,
    FieldDecl,
    TypeDecl,
    EnginePropDecl,
    EngineDecl,
    VarDecl,

    AssignStmt,
    IfBranch,
    IfStmt,
    ForStmt,
    WhileStmt,
    ReturnStmt,
    ExprStmt,
    LiteralExpr,
    IdentifierExpr,
    BinaryExpr,
    UnaryExpr,
    CallArg,
    CallExpr,
    MemberExpr,
    IndexExpr,
    ListExpr,
    TensorExpr,
)


class Parser:
    def __init__(
        self,
        tokens: List[Token],
        source: str = "",
        filename: str = "<input>",
    ) -> None:
        self.tokens = tokens
        self.source_lines = source.replace("\r\n", "\n").split("\n") if source else []
        self.filename = filename
        self.pos = 0

    def _source_line(self, line_num: int) -> Optional[str]:
        if 1 <= line_num <= len(self.source_lines):
            return self.source_lines[line_num - 1]
        return None

    def _current(self) -> Token:
        if self.pos >= len(self.tokens):
            return self.tokens[-1]
        return self.tokens[self.pos]

    def _peek(self, offset: int = 1) -> Token:
        idx = self.pos + offset
        if idx >= len(self.tokens):
            return self.tokens[-1]
        return self.tokens[idx]

    def _is_at_end(self) -> bool:
        return self._current().type == TokenType.EOF

    def _advance(self) -> Token:
        tok = self._current()
        if not self._is_at_end():
            self.pos += 1
        return tok

    def _check(self, *types: TokenType) -> bool:
        return self._current().type in types

    def _match(self, *types: TokenType) -> Optional[Token]:
        if self._check(*types):
            return self._advance()
        return None

    def _expect(self, token_type: TokenType, message: str) -> Token:
        tok = self._current()
        if tok.type == token_type:
            return self._advance()
        raise ParseError(
            f"{message} (got {tok.type.value} '{tok.lexeme}')",
            line=tok.line,
            column=tok.column,
            source_line=self._source_line(tok.line),
            filename=self.filename,
        )

    def _skip_newlines(self) -> None:
        while self._check(TokenType.NEWLINE):
            self._advance()

    def parse(self) -> Program:
        self._skip_newlines()
        module_decl: Optional[ModuleDecl] = None
        if self._check(TokenType.MODULE):
            module_decl = self._parse_module_decl()
            self._skip_newlines()

        statements: List[ASTNode] = []
        while not self._is_at_end():
            self._skip_newlines()
            if self._is_at_end():
                break
            statements.append(self._parse_top_level_stmt())
            self._skip_newlines()

        return Program(line=1, column=1, module_decl=module_decl, statements=statements)

    def _parse_module_decl(self) -> ModuleDecl:
        mod_tok = self._expect(TokenType.MODULE, "Expected 'module' keyword")
        name_tok = self._expect_identifier_or_type("Expected module name after 'module'")
        self._expect_statement_end("Expected newline after module declaration")
        return ModuleDecl(line=mod_tok.line, column=mod_tok.column, name=name_tok.lexeme)

    def _expect_identifier_or_type(self, message: str) -> Token:
        tok = self._current()
        if tok.type in (TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER):
            return self._advance()
        raise ParseError(
            f"{message} (got {tok.type.value} '{tok.lexeme}')",
            line=tok.line,
            column=tok.column,
            source_line=self._source_line(tok.line),
            filename=self.filename,
        )

    def _expect_statement_end(self, message: str) -> None:
        if self._check(TokenType.NEWLINE):
            self._advance()
            return
        if self._check(TokenType.EOF, TokenType.DEDENT):
            return
        tok = self._current()
        raise ParseError(
            f"{message} (got {tok.type.value} '{tok.lexeme}')",
            line=tok.line,
            column=tok.column,
            source_line=self._source_line(tok.line),
            filename=self.filename,
        )

    def _parse_top_level_stmt(self) -> ASTNode:
        if self._check(TokenType.IMPORT):
            return self._parse_import_decl()
        if self._check(TokenType.FN):
            return self._parse_fn_decl()
        if self._check(TokenType.TYPE, TokenType.STRUCT):
            return self._parse_type_decl()
        if (
            self._check(TokenType.IDENTIFIER)
            and self._current().lexeme in ("world", "agent", "npc")
            and self._peek().type in (TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER)
        ):
            return self._parse_engine_decl()
        return self._parse_statement()

    def _parse_engine_decl(self) -> EngineDecl:
        kw_tok = self._advance()
        decl_kind = kw_tok.lexeme
        name_tok = self._expect_identifier_or_type(f"Expected {decl_kind} identifier after '{decl_kind}'")

        properties: List[EnginePropDecl] = []
        use_braces = True

        if self._match(TokenType.LBRACE):
            use_braces = True
            while not self._check(TokenType.RBRACE, TokenType.EOF):
                while self._check(TokenType.NEWLINE, TokenType.COMMA):
                    self._advance()
                if self._check(TokenType.RBRACE, TokenType.EOF):
                    break
                prop_tok = self._expect_identifier_or_type(
                    f"Expected property name inside {decl_kind} '{name_tok.lexeme}'"
                )
                self._expect(TokenType.COLON, f"Expected ':' after property '{prop_tok.lexeme}'")
                prop_val = self._parse_engine_property_value()
                properties.append(
                    EnginePropDecl(
                        name=prop_tok.lexeme,
                        value=prop_val,
                        line=prop_tok.line,
                        column=prop_tok.column,
                    )
                )
                while self._check(TokenType.NEWLINE, TokenType.COMMA):
                    self._advance()
            self._expect(TokenType.RBRACE, f"Expected '}}' closing {decl_kind} '{name_tok.lexeme}'")
            self._expect_statement_end(f"Expected newline after {decl_kind} declaration")
        else:
            use_braces = False
            self._expect(TokenType.COLON, f"Expected '{{' or ':' after {decl_kind} '{name_tok.lexeme}'")
            self._expect(TokenType.NEWLINE, f"Expected newline after {decl_kind} header")
            self._skip_newlines()
            self._expect(TokenType.INDENT, f"Expected indented properties inside {decl_kind} '{name_tok.lexeme}'")
            self._skip_newlines()
            while not self._check(TokenType.DEDENT, TokenType.EOF):
                prop_tok = self._expect_identifier_or_type(
                    f"Expected property name inside {decl_kind} '{name_tok.lexeme}'"
                )
                self._expect(TokenType.COLON, f"Expected ':' after property '{prop_tok.lexeme}'")
                prop_val = self._parse_engine_property_value()
                self._expect_statement_end(f"Expected newline after property '{prop_tok.lexeme}'")
                properties.append(
                    EnginePropDecl(
                        name=prop_tok.lexeme,
                        value=prop_val,
                        line=prop_tok.line,
                        column=prop_tok.column,
                    )
                )
                self._skip_newlines()
            self._expect(TokenType.DEDENT, f"Expected end of indented {decl_kind} block")

        return EngineDecl(
            line=kw_tok.line,
            column=kw_tok.column,
            decl_kind=decl_kind,
            name=name_tok.lexeme,
            properties=properties,
            use_braces=use_braces,
        )

    def _parse_engine_property_value(self) -> ASTNode:
        tok = self._current()
        if self._match(TokenType.STRING_LITERAL):
            return LiteralExpr(line=tok.line, column=tok.column, value=tok.literal, literal_type="String")
        if self._match(TokenType.INT_LITERAL):
            return LiteralExpr(line=tok.line, column=tok.column, value=tok.literal, literal_type="Int")
        if self._match(TokenType.FLOAT_LITERAL):
            return LiteralExpr(line=tok.line, column=tok.column, value=tok.literal, literal_type="Float64")
        if self._match(TokenType.BOOL_LITERAL):
            return LiteralExpr(line=tok.line, column=tok.column, value=tok.literal, literal_type="Bool")
        if self._match(TokenType.LBRACKET):
            elements: List[ASTNode] = []
            while self._check(TokenType.NEWLINE):
                self._advance()
            if not self._check(TokenType.RBRACKET):
                elements.append(self._parse_engine_property_value())
                while self._match(TokenType.COMMA):
                    while self._check(TokenType.NEWLINE):
                        self._advance()
                    if self._check(TokenType.RBRACKET):
                        break
                    elements.append(self._parse_engine_property_value())
            while self._check(TokenType.NEWLINE):
                self._advance()
            self._expect(TokenType.RBRACKET, "Expected ']' closing property list")
            return ListExpr(line=tok.line, column=tok.column, elements=elements)
        if self._check(TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER):
            id_tok = self._advance()
            return LiteralExpr(line=id_tok.line, column=id_tok.column, value=id_tok.lexeme, literal_type="String")
        return self._parse_expression()


    def _parse_import_decl(self) -> ImportDecl:
        imp_tok = self._expect(TokenType.IMPORT, "Expected 'import' keyword")
        if self._check(TokenType.STRING_LITERAL):
            str_tok = self._advance()
            mod_path = str(str_tok.literal).strip()
            if not mod_path:
                raise ParseError(
                    "Import path cannot be empty",
                    line=str_tok.line,
                    column=str_tok.column,
                    source_line=self._source_line(str_tok.line),
                    filename=self.filename,
                )
        else:
            first_tok = self._expect_identifier_or_type("Expected module name after 'import'")
            parts = [first_tok.lexeme]
            while self._match(TokenType.DOT):
                part_tok = self._expect_identifier_or_type("Expected identifier after '.' in import path")
                parts.append(part_tok.lexeme)
            mod_path = ".".join(parts)

        self._expect_statement_end("Expected newline after import declaration")
        return ImportDecl(
            line=imp_tok.line,
            column=imp_tok.column,
            module_path=mod_path,
            alias=mod_path.split(".")[-1].replace(".obs", ""),
        )

    def _parse_type_expr(self) -> str:
        base_tok = self._expect_identifier_or_type("Expected type annotation")
        type_str = base_tok.lexeme
        if self._match(TokenType.LBRACKET):
            inner_args: List[str] = [self._parse_type_expr()]
            while self._match(TokenType.COMMA):
                inner_args.append(self._parse_type_expr())
            self._expect(TokenType.RBRACKET, "Expected ']' closing generic type arguments")
            type_str = f"{type_str}[{', '.join(inner_args)}]"
        return type_str

    def _parse_fn_decl(self) -> FnDecl:
        fn_tok = self._expect(TokenType.FN, "Expected 'fn'")
        name_tok = self._expect(TokenType.IDENTIFIER, "Expected function name after 'fn'")
        self._expect(TokenType.LPAREN, "Expected '(' after function name")

        params: List[Param] = []
        if not self._check(TokenType.RPAREN):
            params.append(self._parse_param())
            while self._match(TokenType.COMMA):
                params.append(self._parse_param())

        self._expect(TokenType.RPAREN, "Expected ')' after function parameters")

        return_type = "Void"
        if self._match(TokenType.ARROW):
            return_type = self._parse_type_expr()

        self._expect(TokenType.COLON, "Expected ':' before function body")
        body = self._parse_block()
        return FnDecl(
            line=fn_tok.line,
            column=fn_tok.column,
            name=name_tok.lexeme,
            params=params,
            return_type=return_type,
            body=body,
        )

    def _parse_param(self) -> Param:
        p_tok = self._expect(TokenType.IDENTIFIER, "Expected parameter name")
        self._expect(TokenType.COLON, f"Expected ':' and type annotation for parameter '{p_tok.lexeme}'")
        p_type = self._parse_type_expr()
        return Param(
            name=p_tok.lexeme,
            type_annotation=p_type,
            line=p_tok.line,
            column=p_tok.column,
        )

    def _parse_type_decl(self) -> TypeDecl:
        type_tok = self._advance() if self._check(TokenType.TYPE, TokenType.STRUCT) else self._expect(TokenType.TYPE, "Expected 'type' or 'struct'")
        name_tok = self._expect_identifier_or_type("Expected custom type name after 'type'")
        self._expect(TokenType.COLON, "Expected ':' after custom type name")
        self._expect(TokenType.NEWLINE, "Expected newline after type header")
        self._expect(TokenType.INDENT, "Expected indented field declarations inside 'type'")

        fields: List[FieldDecl] = []
        self._skip_newlines()
        while not self._check(TokenType.DEDENT, TokenType.EOF):
            f_tok = self._expect(TokenType.IDENTIFIER, "Expected field name in type declaration")
            self._expect(TokenType.COLON, f"Expected ':' after field '{f_tok.lexeme}'")
            f_type = self._parse_type_expr()
            self._expect_statement_end("Expected newline after field declaration")
            fields.append(
                FieldDecl(
                    name=f_tok.lexeme,
                    type_annotation=f_type,
                    line=f_tok.line,
                    column=f_tok.column,
                )
            )
            self._skip_newlines()

        self._expect(TokenType.DEDENT, "Expected end of indented type block")
        if not fields:
            raise ParseError(
                f"Custom type '{name_tok.lexeme}' must declare at least one field",
                line=type_tok.line,
                column=type_tok.column,
                source_line=self._source_line(type_tok.line),
                filename=self.filename,
            )
        return TypeDecl(
            line=type_tok.line,
            column=type_tok.column,
            name=name_tok.lexeme,
            fields=fields,
        )

    def _parse_block(self) -> List[ASTNode]:
        self._expect(TokenType.NEWLINE, "Expected newline before indented block")
        self._skip_newlines()
        self._expect(TokenType.INDENT, "Expected indented block")
        stmts: List[ASTNode] = []
        self._skip_newlines()
        while not self._check(TokenType.DEDENT, TokenType.EOF):
            stmts.append(self._parse_statement())
            self._skip_newlines()
        self._expect(TokenType.DEDENT, "Expected dedent at end of block")
        return stmts

    def _parse_statement(self) -> ASTNode:
        if self._check(TokenType.LET, TokenType.MUT):
            return self._parse_var_decl()
        if self._check(TokenType.IF):
            return self._parse_if_stmt()
        if self._check(TokenType.FOR):
            return self._parse_for_stmt()
        if self._check(TokenType.WHILE):
            return self._parse_while_stmt()
        if self._check(TokenType.RETURN):
            return self._parse_return_stmt()
        if self._check(TokenType.FN):
            return self._parse_fn_decl()
        return self._parse_assignment_or_expr_stmt()

    def _parse_var_decl(self) -> VarDecl:
        kw_tok = self._advance()
        mutable = kw_tok.type == TokenType.MUT
        name_tok = self._expect(TokenType.IDENTIFIER, f"Expected variable name after '{kw_tok.lexeme}'")

        type_annotation: Optional[str] = None
        if self._match(TokenType.COLON):
            type_annotation = self._parse_type_expr()

        self._expect(TokenType.ASSIGN, f"Expected '=' in declaration of '{name_tok.lexeme}'")
        init_expr = self._parse_expression()
        self._expect_statement_end("Expected newline after variable declaration")

        return VarDecl(
            line=kw_tok.line,
            column=kw_tok.column,
            name=name_tok.lexeme,
            mutable=mutable,
            type_annotation=type_annotation,
            initializer=init_expr,
        )

    def _parse_if_stmt(self) -> IfStmt:
        if_tok = self._expect(TokenType.IF, "Expected 'if'")
        cond = self._parse_expression()
        self._expect(TokenType.COLON, "Expected ':' after 'if' condition")
        body = self._parse_block()

        branches: List[IfBranch] = [
            IfBranch(condition=cond, body=body, line=if_tok.line, column=if_tok.column)
        ]

        self._skip_newlines()
        while self._check(TokenType.ELIF):
            elif_tok = self._advance()
            elif_cond = self._parse_expression()
            self._expect(TokenType.COLON, "Expected ':' after 'elif' condition")
            elif_body = self._parse_block()
            branches.append(
                IfBranch(
                    condition=elif_cond,
                    body=elif_body,
                    line=elif_tok.line,
                    column=elif_tok.column,
                )
            )
            self._skip_newlines()

        else_body: Optional[List[ASTNode]] = None
        if self._check(TokenType.ELSE):
            self._advance()
            self._expect(TokenType.COLON, "Expected ':' after 'else'")
            else_body = self._parse_block()

        return IfStmt(
            line=if_tok.line,
            column=if_tok.column,
            branches=branches,
            else_body=else_body,
        )

    def _parse_for_stmt(self) -> ForStmt:
        for_tok = self._expect(TokenType.FOR, "Expected 'for'")
        iter_tok = self._expect(TokenType.IDENTIFIER, "Expected loop variable name after 'for'")
        self._expect(TokenType.IN, "Expected 'in' after loop variable")
        iterable = self._parse_expression()
        self._expect(TokenType.COLON, "Expected ':' after 'for' iterable")
        body = self._parse_block()
        return ForStmt(
            line=for_tok.line,
            column=for_tok.column,
            iterator_name=iter_tok.lexeme,
            iterable=iterable,
            body=body,
        )

    def _parse_while_stmt(self) -> WhileStmt:
        while_tok = self._expect(TokenType.WHILE, "Expected 'while'")
        cond = self._parse_expression()
        self._expect(TokenType.COLON, "Expected ':' after 'while' condition")
        body = self._parse_block()
        return WhileStmt(
            line=while_tok.line,
            column=while_tok.column,
            condition=cond,
            body=body,
        )

    def _parse_return_stmt(self) -> ReturnStmt:
        ret_tok = self._expect(TokenType.RETURN, "Expected 'return'")
        if self._check(TokenType.NEWLINE, TokenType.DEDENT, TokenType.EOF):
            self._expect_statement_end("Expected newline after 'return'")
            return ReturnStmt(line=ret_tok.line, column=ret_tok.column, value=None)
        val = self._parse_expression()
        self._expect_statement_end("Expected newline after return expression")
        return ReturnStmt(line=ret_tok.line, column=ret_tok.column, value=val)

    def _parse_assignment_or_expr_stmt(self) -> ASTNode:
        expr = self._parse_expression()
        if self._check(
            TokenType.ASSIGN,
            TokenType.PLUS_ASSIGN,
            TokenType.MINUS_ASSIGN,
            TokenType.STAR_ASSIGN,
            TokenType.SLASH_ASSIGN,
        ):
            op_tok = self._advance()
            if not isinstance(expr, (IdentifierExpr, MemberExpr, IndexExpr)):
                raise ParseError(
                    "Invalid assignment target",
                    line=op_tok.line,
                    column=op_tok.column,
                    source_line=self._source_line(op_tok.line),
                    filename=self.filename,
                )
            rhs = self._parse_expression()
            self._expect_statement_end("Expected newline after assignment")
            return AssignStmt(
                line=expr.line,
                column=expr.column,
                target=expr,
                operator=op_tok.lexeme,
                value=rhs,
            )

        self._expect_statement_end("Expected newline after expression statement")
        return ExprStmt(line=expr.line, column=expr.column, expression=expr)

    # --- Expressions ---

    def _parse_expression(self) -> ASTNode:
        return self._parse_or()

    def _parse_or(self) -> ASTNode:
        expr = self._parse_and()
        while self._match(TokenType.OR):
            right = self._parse_and()
            expr = BinaryExpr(line=expr.line, column=expr.column, left=expr, operator="or", right=right)
        return expr

    def _parse_and(self) -> ASTNode:
        expr = self._parse_not()
        while self._match(TokenType.AND):
            right = self._parse_not()
            expr = BinaryExpr(line=expr.line, column=expr.column, left=expr, operator="and", right=right)
        return expr

    def _parse_not(self) -> ASTNode:
        if self._check(TokenType.NOT):
            op = self._advance()
            operand = self._parse_not()
            return UnaryExpr(line=op.line, column=op.column, operator="not", operand=operand)
        return self._parse_equality()

    def _parse_equality(self) -> ASTNode:
        expr = self._parse_comparison()
        while self._check(TokenType.EQ, TokenType.NEQ):
            op = self._advance()
            right = self._parse_comparison()
            expr = BinaryExpr(line=expr.line, column=expr.column, left=expr, operator=op.lexeme, right=right)
        return expr

    def _parse_comparison(self) -> ASTNode:
        expr = self._parse_additive()
        while self._check(TokenType.LT, TokenType.LTE, TokenType.GT, TokenType.GTE):
            op = self._advance()
            right = self._parse_additive()
            expr = BinaryExpr(line=expr.line, column=expr.column, left=expr, operator=op.lexeme, right=right)
        return expr

    def _parse_additive(self) -> ASTNode:
        expr = self._parse_multiplicative()
        while self._check(TokenType.PLUS, TokenType.MINUS):
            op = self._advance()
            right = self._parse_multiplicative()
            expr = BinaryExpr(line=expr.line, column=expr.column, left=expr, operator=op.lexeme, right=right)
        return expr

    def _parse_multiplicative(self) -> ASTNode:
        expr = self._parse_power()
        while self._check(TokenType.STAR, TokenType.SLASH, TokenType.PERCENT, TokenType.AT):
            op = self._advance()
            right = self._parse_power()
            expr = BinaryExpr(line=expr.line, column=expr.column, left=expr, operator=op.lexeme, right=right)
        return expr

    def _parse_power(self) -> ASTNode:
        expr = self._parse_unary()
        if self._match(TokenType.POWER):
            right = self._parse_power()
            return BinaryExpr(line=expr.line, column=expr.column, left=expr, operator="**", right=right)
        return expr

    def _parse_unary(self) -> ASTNode:
        if self._check(TokenType.MINUS, TokenType.PLUS):
            op = self._advance()
            operand = self._parse_unary()
            return UnaryExpr(line=op.line, column=op.column, operator=op.lexeme, operand=operand)
        return self._parse_postfix()

    def _parse_postfix(self) -> ASTNode:
        expr = self._parse_primary()
        while True:
            if self._match(TokenType.LPAREN):
                args: List[CallArg] = []
                if not self._check(TokenType.RPAREN):
                    args.append(self._parse_call_arg())
                    while self._match(TokenType.COMMA):
                        args.append(self._parse_call_arg())
                self._expect(TokenType.RPAREN, "Expected ')' after arguments")
                expr = CallExpr(line=expr.line, column=expr.column, callee=expr, args=args)
            elif self._match(TokenType.DOT):
                prop = self._expect_identifier_or_type("Expected property name after '.'")
                expr = MemberExpr(
                    line=expr.line,
                    column=expr.column,
                    object_expr=expr,
                    property_name=prop.lexeme,
                )
            elif self._match(TokenType.LBRACKET):
                idx_expr = self._parse_expression()
                self._expect(TokenType.RBRACKET, "Expected ']' after index expression")
                expr = IndexExpr(
                    line=expr.line,
                    column=expr.column,
                    object_expr=expr,
                    index_expr=idx_expr,
                )
            else:
                break
        return expr

    def _parse_call_arg(self) -> CallArg:
        if self._check(TokenType.IDENTIFIER) and self._peek().type == TokenType.COLON:
            name_tok = self._advance()
            self._advance()  # Consume ':'
            val = self._parse_expression()
            return CallArg(value=val, name=name_tok.lexeme)
        return CallArg(value=self._parse_expression(), name=None)

    def _parse_primary(self) -> ASTNode:
        tok = self._current()

        if self._match(TokenType.INT_LITERAL):
            return LiteralExpr(line=tok.line, column=tok.column, value=tok.literal, literal_type="Int")

        if self._match(TokenType.FLOAT_LITERAL):
            return LiteralExpr(line=tok.line, column=tok.column, value=tok.literal, literal_type="Float64")

        if self._match(TokenType.STRING_LITERAL):
            return LiteralExpr(line=tok.line, column=tok.column, value=tok.literal, literal_type="String")

        if self._match(TokenType.BOOL_LITERAL):
            return LiteralExpr(line=tok.line, column=tok.column, value=tok.literal, literal_type="Bool")

        if self._match(TokenType.TENSOR):
            self._expect(TokenType.LPAREN, "Expected '(' after 'tensor'")
            data_expr = self._parse_expression()
            self._expect(TokenType.RPAREN, "Expected ')' after tensor argument")
            return TensorExpr(line=tok.line, column=tok.column, data_expr=data_expr)

        if self._match(TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER):
            return IdentifierExpr(line=tok.line, column=tok.column, name=tok.lexeme)

        if self._match(TokenType.LPAREN):
            inner = self._parse_expression()
            self._expect(TokenType.RPAREN, "Expected ')' after parenthesized expression")
            return inner

        if self._match(TokenType.LBRACKET):
            elements: List[ASTNode] = []
            if not self._check(TokenType.RBRACKET):
                elements.append(self._parse_expression())
                while self._match(TokenType.COMMA):
                    if self._check(TokenType.RBRACKET):
                        break
                    elements.append(self._parse_expression())
            self._expect(TokenType.RBRACKET, "Expected ']' at end of list literal")
            return ListExpr(line=tok.line, column=tok.column, elements=elements)

        raise ParseError(
            f"Unexpected token {tok.type.value} '{tok.lexeme}' in expression",
            line=tok.line,
            column=tok.column,
            source_line=self._source_line(tok.line),
            filename=self.filename,
        )
