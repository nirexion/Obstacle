"""Recursive-descent and precedence-climbing parser for the OBSTACLE language."""

from typing import List, Optional
from compiler.diagnostics.errors import ParseError
from compiler.lexer.tokens import Token, TokenType
from compiler.parser.ast_nodes import (
    ASTNode,
    AttemptStmt,
    AssignStmt,
    AwaitExpr,
    BinaryExpr,
    BreakStmt,
    CallArg,
    CallExpr,
    CastExpr,
    ContinueStmt,
    EngineDecl,
    EnginePropDecl,
    ExprStmt,
    FieldDecl,
    FnDecl,
    ForStmt,
    IdentifierExpr,
    IfBranch,
    IfStmt,
    ImportDecl,
    IndexExpr,
    ListExpr,
    LiteralExpr,
    LoopStmt,
    MatchArm,
    MatchStmt,
    MemberExpr,
    ModuleDecl,
    OwnershipExpr,
    Param,
    Program,
    RaiseStmt,
    RangeExpr,
    ReleaseStmt,
    ReturnStmt,
    SpawnExpr,
    TensorExpr,
    TryPropagateExpr,
    TypeDecl,
    UnaryExpr,
    VarDecl,
    WhileStmt,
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

    def _error(self, message: str, tok: Token, suggestion: Optional[str] = None) -> ParseError:
        return ParseError(
            message,
            line=tok.line,
            column=tok.column,
            source_line=self._source_line(tok.line),
            filename=self.filename,
            suggestion=suggestion,
        )

    def _expect(self, token_type: TokenType, message: str, suggestion: Optional[str] = None) -> Token:
        tok = self._current()
        if tok.type == token_type:
            return self._advance()
        raise self._error(f"{message} (got {tok.type.value} '{tok.lexeme}')", tok, suggestion=suggestion)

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
            stmt = self._parse_top_level_stmt()
            if stmt is not None:
                statements.append(stmt)
            self._skip_newlines()

        # If a zero-parameter `action main()` / `fn main()` is declared with no explicit top-level `main()` call,
        # auto-invoke it (matches v1.0 Rust native entry-point semantics without double-calling explicit `main()`).
        main_fn = next(
            (
                s
                for s in statements
                if isinstance(s, FnDecl)
                and s.name == "main"
                and all(p.default_value is not None for p in s.params)
            ),
            None,
        )
        if main_fn is not None:
            has_explicit_main_call = any(
                isinstance(s, ExprStmt)
                and isinstance(s.expression, CallExpr)
                and isinstance(s.expression.callee, IdentifierExpr)
                and s.expression.callee.name == "main"
                for s in statements
            )
            if not has_explicit_main_call:
                statements.append(
                    ExprStmt(
                        line=main_fn.line,
                        column=main_fn.column,
                        expression=CallExpr(
                            line=main_fn.line,
                            column=main_fn.column,
                            callee=IdentifierExpr(line=main_fn.line, column=main_fn.column, name="main"),
                            args=[],
                        ),
                    )
                )

        return Program(line=1, column=1, module_decl=module_decl, statements=statements)

    def _parse_module_decl(self) -> ModuleDecl:
        mod_tok = self._expect(TokenType.MODULE, "Expected 'module' keyword")
        name_tok = self._expect_identifier_or_type("Expected module name after 'module'")
        parts = [name_tok.lexeme]
        while self._match(TokenType.DOT):
            part = self._expect_identifier_or_type("Expected identifier after '.' in module name")
            parts.append(part.lexeme)
        self._expect_statement_end("Expected newline after module declaration")
        return ModuleDecl(line=mod_tok.line, column=mod_tok.column, name=".".join(parts))

    def _expect_identifier_or_type(self, message: str) -> Token:
        tok = self._current()
        if tok.type in (TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER):
            return self._advance()
        raise self._error(f"{message} (got {tok.type.value} '{tok.lexeme}')", tok)

    def _expect_statement_end(self, message: str) -> None:
        if self._check(TokenType.NEWLINE):
            self._advance()
            return
        if self._check(TokenType.EOF, TokenType.DEDENT):
            return
        tok = self._current()
        raise self._error(f"{message} (got {tok.type.value} '{tok.lexeme}')", tok)

    def _parse_top_level_stmt(self) -> Optional[ASTNode]:
        if self._check(TokenType.IMPORT):
            return self._parse_import_decl()
        if self._check(TokenType.ASYNC):
            return self._parse_fn_decl()
        if self._check(TokenType.FN, TokenType.ACTION):
            return self._parse_fn_decl()
        if self._check(TokenType.TYPE, TokenType.STRUCT, TokenType.DATA):
            return self._parse_type_decl()
        if (
            self._check(TokenType.IDENTIFIER)
            and self._current().lexeme in ("interface", "implement")
            and self._peek().type in (TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER)
        ):
            self._skip_v1_interface_or_impl_block()
            return None
        if (
            self._check(TokenType.IDENTIFIER)
            and self._current().lexeme in ("world", "agent", "npc", "network", "entity", "scene", "system")
            and self._peek().type in (TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER)
        ):
            return self._parse_engine_decl()
        return self._parse_statement()

    def _skip_v1_interface_or_impl_block(self) -> None:
        # Consume header line up to ':' and newline, then consume balanced INDENT..DEDENT block
        while not self._check(TokenType.NEWLINE, TokenType.EOF):
            self._advance()
        self._skip_newlines()
        if self._match(TokenType.INDENT):
            depth = 1
            while depth > 0 and not self._is_at_end():
                if self._match(TokenType.INDENT):
                    depth += 1
                elif self._match(TokenType.DEDENT):
                    depth -= 1
                else:
                    self._advance()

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
            self._parse_indented_engine_props(prefix="", properties=properties)
            self._expect(TokenType.DEDENT, f"Expected end of indented {decl_kind} block")

        return EngineDecl(
            line=kw_tok.line,
            column=kw_tok.column,
            decl_kind=decl_kind,
            name=name_tok.lexeme,
            properties=properties,
            use_braces=use_braces,
        )

    def _parse_indented_engine_props(self, prefix: str, properties: List[EnginePropDecl]) -> None:
        self._skip_newlines()
        item_idx = 0
        while not self._check(TokenType.DEDENT, TokenType.EOF):
            prop_tok = self._current()
            if self._check(TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER):
                self._advance()
                key_name = prop_tok.lexeme
                # Handle `component Transform:` or `scene MainScene` or `allow document_analysis`
                if self._check(TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER):
                    second_tok = self._advance()
                    if self._match(TokenType.COLON):
                        nested_prefix = f"{prefix}{key_name}.{second_tok.lexeme}."
                        if self._check(TokenType.NEWLINE):
                            self._skip_newlines()
                            if self._match(TokenType.INDENT):
                                self._parse_indented_engine_props(nested_prefix, properties)
                                self._expect(TokenType.DEDENT, "Expected end of nested engine sub-block")
                        else:
                            val = self._parse_engine_property_value()
                            self._expect_statement_end("Expected newline after engine property")
                            properties.append(
                                EnginePropDecl(
                                    name=f"{prefix}{key_name}.{second_tok.lexeme}",
                                    value=val,
                                    line=prop_tok.line,
                                    column=prop_tok.column,
                                )
                            )
                    else:
                        # Directive form: e.g. `allow document_analysis`, `scene MainScene`
                        rest = [second_tok.lexeme]
                        while not self._check(TokenType.NEWLINE, TokenType.DEDENT, TokenType.EOF):
                            rest.append(self._advance().lexeme)
                        self._expect_statement_end("Expected newline after engine directive")
                        full_key = f"{prefix}{key_name}_{item_idx}" if prefix else f"{key_name}_{item_idx}"
                        item_idx += 1
                        properties.append(
                            EnginePropDecl(
                                name=full_key,
                                value=LiteralExpr(
                                    line=prop_tok.line,
                                    column=prop_tok.column,
                                    value=" ".join(rest),
                                    literal_type="String",
                                ),
                                line=prop_tok.line,
                                column=prop_tok.column,
                            )
                        )
                elif self._match(TokenType.COLON):
                    if self._check(TokenType.NEWLINE):
                        self._skip_newlines()
                        if self._match(TokenType.INDENT):
                            self._parse_indented_engine_props(f"{prefix}{key_name}.", properties)
                            self._expect(TokenType.DEDENT, "Expected end of nested engine sub-block")
                    else:
                        prop_val = self._parse_engine_property_value()
                        self._expect_statement_end(f"Expected newline after property '{key_name}'")
                        properties.append(
                            EnginePropDecl(
                                name=f"{prefix}{key_name}",
                                value=prop_val,
                                line=prop_tok.line,
                                column=prop_tok.column,
                            )
                        )
                else:
                    # Expression/call line inside block, e.g. `research("Artificial intelligence")`
                    parts = [key_name]
                    while not self._check(TokenType.NEWLINE, TokenType.DEDENT, TokenType.EOF):
                        parts.append(self._advance().lexeme)
                    self._expect_statement_end("Expected newline inside engine block")
                    full_key = prefix.rstrip(".") if prefix else f"item_{item_idx}"
                    item_idx += 1
                    properties.append(
                        EnginePropDecl(
                            name=full_key,
                            value=LiteralExpr(
                                line=prop_tok.line,
                                column=prop_tok.column,
                                value="".join(parts),
                                literal_type="String",
                            ),
                            line=prop_tok.line,
                            column=prop_tok.column,
                        )
                    )
            else:
                # Consume any other line inside nested sub-block cleanly
                parts = []
                while not self._check(TokenType.NEWLINE, TokenType.DEDENT, TokenType.EOF):
                    parts.append(self._advance().lexeme)
                self._expect_statement_end("Expected newline inside engine block")
                if parts:
                    full_key = f"{prefix}item_{item_idx}"
                    item_idx += 1
                    properties.append(
                        EnginePropDecl(
                            name=full_key,
                            value=LiteralExpr(
                                line=prop_tok.line,
                                column=prop_tok.column,
                                value=" ".join(parts),
                                literal_type="String",
                            ),
                            line=prop_tok.line,
                            column=prop_tok.column,
                        )
                    )
            self._skip_newlines()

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
            val_str = id_tok.lexeme
            # Capture optional generic type args `<...>` and/or constructor args `(...)` inside engine specs
            if self._check(TokenType.LT):
                depth = 0
                while not self._check(TokenType.NEWLINE, TokenType.DEDENT, TokenType.EOF):
                    t = self._advance()
                    val_str += t.lexeme
                    if t.type == TokenType.LT:
                        depth += 1
                    elif t.type == TokenType.GT:
                        depth -= 1
                        if depth <= 0:
                            break
            if self._check(TokenType.LPAREN):
                depth = 0
                while not self._check(TokenType.NEWLINE, TokenType.DEDENT, TokenType.EOF):
                    t = self._advance()
                    val_str += t.lexeme
                    if t.type == TokenType.LPAREN:
                        depth += 1
                    elif t.type == TokenType.RPAREN:
                        depth -= 1
                        if depth <= 0:
                            break
            return LiteralExpr(line=id_tok.line, column=id_tok.column, value=val_str, literal_type="String")
        return self._parse_expression()

    def _parse_import_decl(self) -> ImportDecl:
        imp_tok = self._expect(TokenType.IMPORT, "Expected 'import' keyword")
        if self._check(TokenType.STRING_LITERAL):
            str_tok = self._advance()
            mod_path = str(str_tok.literal).strip()
            if not mod_path:
                raise self._error("Import path cannot be empty", str_tok)
        else:
            first_tok = self._expect_identifier_or_type("Expected module name after 'import'")
            parts = [first_tok.lexeme]
            while self._match(TokenType.DOT):
                part_tok = self._expect_identifier_or_type("Expected identifier after '.' in import path")
                parts.append(part_tok.lexeme)
            mod_path = ".".join(parts)

        alias = mod_path.split(".")[-1].replace(".obs", "")
        if self._match(TokenType.AS):
            alias_tok = self._expect_identifier_or_type("Expected alias name after 'as' in import")
            alias = alias_tok.lexeme

        self._expect_statement_end("Expected newline after import declaration")
        return ImportDecl(
            line=imp_tok.line,
            column=imp_tok.column,
            module_path=mod_path,
            alias=alias,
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
        elif self._match(TokenType.LT):
            inner_args = [self._parse_type_expr()]
            while self._match(TokenType.COMMA):
                inner_args.append(self._parse_type_expr())
            self._expect(TokenType.GT, "Expected '>' closing generic type arguments")
            type_str = f"{type_str}[{', '.join(inner_args)}]"
        return type_str

    def _parse_optional_generic_params(self) -> List[str]:
        generics: List[str] = []
        if self._match(TokenType.LT):
            generics.append(self._expect_identifier_or_type("Expected generic type parameter").lexeme)
            while self._match(TokenType.COMMA):
                if self._check(TokenType.GT):
                    break
                generics.append(self._expect_identifier_or_type("Expected generic type parameter").lexeme)
            self._expect(TokenType.GT, "Expected '>' after generic type parameters")
        return generics

    def _parse_fn_decl(self) -> FnDecl:
        is_async = False
        start_tok = self._current()
        if self._match(TokenType.ASYNC):
            is_async = True
        fn_tok = self._advance() if self._check(TokenType.FN, TokenType.ACTION) else self._expect(TokenType.FN, "Expected 'fn' or 'action'")
        name_tok = self._expect(TokenType.IDENTIFIER, f"Expected function name after '{fn_tok.lexeme}'")
        generic_params = self._parse_optional_generic_params()
        self._expect(TokenType.LPAREN, "Expected '(' after function name")

        params: List[Param] = []
        self._skip_newlines()
        if not self._check(TokenType.RPAREN):
            params.append(self._parse_param())
            while self._match(TokenType.COMMA):
                self._skip_newlines()
                if self._check(TokenType.RPAREN):
                    break
                params.append(self._parse_param())
        self._skip_newlines()
        self._expect(TokenType.RPAREN, "Expected ')' after function parameters")

        return_type = "Void"
        return_type_explicit = False
        if self._match(TokenType.ARROW):
            return_type = self._parse_type_expr()
            return_type_explicit = True
        elif fn_tok.type == TokenType.FN:
            # Preserve exact v0.1 behavior for `fn` declarations without `->`: explicit Void
            return_type_explicit = True

        self._expect(
            TokenType.COLON,
            "Expected ':' before function body",
            suggestion=f"Add ':' at the end of the '{fn_tok.lexeme} {name_tok.lexeme}(...)' header line.",
        )
        body = self._parse_block()
        return FnDecl(
            line=start_tok.line,
            column=start_tok.column,
            name=name_tok.lexeme,
            params=params,
            return_type=return_type,
            body=body,
            return_type_explicit=return_type_explicit,
            generic_params=generic_params,
            is_async=is_async,
        )

    def _parse_param(self) -> Param:
        p_tok = self._expect(TokenType.IDENTIFIER, "Expected parameter name")
        p_type = "Any"
        if self._match(TokenType.COLON):
            p_type = self._parse_type_expr()
        default_val: Optional[ASTNode] = None
        if self._match(TokenType.ASSIGN):
            default_val = self._parse_expression()
        return Param(
            name=p_tok.lexeme,
            type_annotation=p_type,
            line=p_tok.line,
            column=p_tok.column,
            default_value=default_val,
        )

    def _parse_type_decl(self) -> TypeDecl:
        type_tok = (
            self._advance()
            if self._check(TokenType.TYPE, TokenType.STRUCT, TokenType.DATA)
            else self._expect(TokenType.TYPE, "Expected 'type', 'struct', or 'data'")
        )
        name_tok = self._expect_identifier_or_type(f"Expected custom type name after '{type_tok.lexeme}'")
        generic_params = self._parse_optional_generic_params()
        self._expect(TokenType.COLON, "Expected ':' after custom type name")
        self._expect(TokenType.NEWLINE, "Expected newline after type header")
        self._skip_newlines()
        self._expect(TokenType.INDENT, f"Expected indented field declarations inside '{type_tok.lexeme}'")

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
            raise self._error(
                f"Custom type '{name_tok.lexeme}' must declare at least one field",
                type_tok,
                suggestion=f"Add at least one 'field_name: Type' line inside '{type_tok.lexeme} {name_tok.lexeme}:'.",
            )
        return TypeDecl(
            line=type_tok.line,
            column=type_tok.column,
            name=name_tok.lexeme,
            fields=fields,
            generic_params=generic_params,
        )

    def _parse_block(self) -> List[ASTNode]:
        self._expect(TokenType.NEWLINE, "Expected newline before indented block")
        self._skip_newlines()
        self._expect(
            TokenType.INDENT,
            "Expected indented block",
            suggestion="Indent the statements inside this block with 4 spaces.",
        )
        stmts: List[ASTNode] = []
        self._skip_newlines()
        while not self._check(TokenType.DEDENT, TokenType.EOF):
            stmts.append(self._parse_statement())
            self._skip_newlines()
        self._expect(TokenType.DEDENT, "Expected dedent at end of block")
        return stmts

    def _parse_statement(self) -> ASTNode:
        if self._check(TokenType.LET, TokenType.MUT, TokenType.STORE, TokenType.CHANGE, TokenType.SEAL):
            return self._parse_var_decl()
        if self._check(TokenType.IF, TokenType.WHEN):
            return self._parse_if_stmt()
        if self._check(TokenType.FOR):
            return self._parse_for_stmt()
        if self._check(TokenType.WHILE):
            return self._parse_while_stmt()
        if self._check(TokenType.LOOP):
            return self._parse_loop_stmt()
        if self._check(TokenType.BREAK):
            tok = self._advance()
            self._expect_statement_end("Expected newline after 'break'")
            return BreakStmt(line=tok.line, column=tok.column)
        if self._check(TokenType.CONTINUE):
            tok = self._advance()
            self._expect_statement_end("Expected newline after 'continue'")
            return ContinueStmt(line=tok.line, column=tok.column)
        if self._check(TokenType.MATCH):
            return self._parse_match_stmt()
        if self._check(TokenType.ATTEMPT):
            return self._parse_attempt_stmt()
        if self._check(TokenType.RAISE):
            return self._parse_raise_stmt()
        if self._check(TokenType.RETURN):
            return self._parse_return_stmt()
        if self._check(TokenType.ASYNC, TokenType.FN, TokenType.ACTION):
            return self._parse_fn_decl()
        if self._check(TokenType.TYPE, TokenType.STRUCT, TokenType.DATA):
            return self._parse_type_decl()
        if (
            self._check(TokenType.IDENTIFIER)
            and self._current().lexeme == "release"
            and self._peek().type in (TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER)
        ):
            rel_tok = self._advance()
            target_expr = self._parse_expression()
            self._expect_statement_end("Expected newline after 'release' statement")
            return ReleaseStmt(line=rel_tok.line, column=rel_tok.column, target=target_expr)
        return self._parse_assignment_or_expr_stmt()

    def _parse_var_decl(self) -> ASTNode:
        kw_tok = self._advance()
        is_change = kw_tok.type == TokenType.CHANGE
        is_const = kw_tok.type == TokenType.SEAL
        mutable = kw_tok.type in (TokenType.MUT, TokenType.CHANGE)

        # Support `change obj.field = val`, `change arr[0] = val`, or `change count += 1`
        if is_change and self._check(TokenType.IDENTIFIER) and self._peek().type in (
            TokenType.DOT,
            TokenType.LBRACKET,
            TokenType.PLUS_ASSIGN,
            TokenType.MINUS_ASSIGN,
            TokenType.STAR_ASSIGN,
            TokenType.SLASH_ASSIGN,
        ):
            target_expr = self._parse_postfix()
            if not isinstance(target_expr, (IdentifierExpr, MemberExpr, IndexExpr)):
                raise self._error("Invalid assignment target after 'change'", kw_tok)
            if not self._check(
                TokenType.ASSIGN,
                TokenType.PLUS_ASSIGN,
                TokenType.MINUS_ASSIGN,
                TokenType.STAR_ASSIGN,
                TokenType.SLASH_ASSIGN,
            ):
                raise self._error("Expected assignment operator ('=', '+=', '-=', '*=', '/=') after 'change' target", self._current())
            op_tok = self._advance()
            rhs = self._parse_expression()
            self._expect_statement_end("Expected newline after assignment")
            return AssignStmt(
                line=kw_tok.line,
                column=kw_tok.column,
                target=target_expr,
                operator=op_tok.lexeme,
                value=rhs,
            )

        name_tok = self._expect(TokenType.IDENTIFIER, f"Expected variable name after '{kw_tok.lexeme}'")

        type_annotation: Optional[str] = None
        if self._match(TokenType.COLON):
            type_annotation = self._parse_type_expr()

        self._expect(
            TokenType.ASSIGN,
            f"Expected '=' in declaration of '{name_tok.lexeme}'",
            suggestion=f"Example: {kw_tok.lexeme} {name_tok.lexeme} = value",
        )
        init_expr = self._parse_expression()
        self._expect_statement_end("Expected newline after variable declaration")

        return VarDecl(
            line=kw_tok.line,
            column=kw_tok.column,
            name=name_tok.lexeme,
            mutable=mutable,
            type_annotation=type_annotation,
            initializer=init_expr,
            is_const=is_const,
            is_change=is_change,
        )

    def _parse_if_stmt(self) -> IfStmt:
        if_tok = self._advance()  # 'if' or 'when'
        kw_name = if_tok.lexeme
        cond = self._parse_expression()
        self._expect(
            TokenType.COLON,
            f"Expected ':' after '{kw_name}' condition",
            suggestion=f"End the '{kw_name}' line with ':' before the indented block.",
        )
        body = self._parse_block()

        branches: List[IfBranch] = [
            IfBranch(condition=cond, body=body, line=if_tok.line, column=if_tok.column)
        ]

        self._skip_newlines()
        while self._check(TokenType.ELIF) or (
            self._check(TokenType.OTHERWISE) and self._peek().type == TokenType.WHEN
        ):
            elif_tok = self._advance()
            if elif_tok.type == TokenType.OTHERWISE:
                self._advance()  # consume 'when'
                branch_kw = "otherwise when"
            else:
                branch_kw = "elif"
            elif_cond = self._parse_expression()
            self._expect(TokenType.COLON, f"Expected ':' after '{branch_kw}' condition")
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
        if self._check(TokenType.ELSE, TokenType.OTHERWISE):
            else_tok = self._advance()
            self._expect(TokenType.COLON, f"Expected ':' after '{else_tok.lexeme}'")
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

    def _parse_loop_stmt(self) -> LoopStmt:
        loop_tok = self._expect(TokenType.LOOP, "Expected 'loop'")
        count_expr: Optional[ASTNode] = None
        if not self._check(TokenType.COLON):
            count_expr = self._parse_expression()
        self._expect(TokenType.COLON, "Expected ':' after 'loop' header")
        body = self._parse_block()
        return LoopStmt(
            line=loop_tok.line,
            column=loop_tok.column,
            count_expr=count_expr,
            body=body,
        )

    def _parse_match_stmt(self) -> MatchStmt:
        match_tok = self._expect(TokenType.MATCH, "Expected 'match'")
        subject = self._parse_expression()
        self._expect(TokenType.COLON, "Expected ':' after 'match' expression")
        self._expect(TokenType.NEWLINE, "Expected newline after 'match' header")
        self._skip_newlines()
        self._expect(TokenType.INDENT, "Expected indented match arms")

        arms: List[MatchArm] = []
        self._skip_newlines()
        while not self._check(TokenType.DEDENT, TokenType.EOF):
            arm_tok = self._current()
            pattern: Optional[ASTNode]
            if self._check(TokenType.OTHERWISE):
                self._advance()
                pattern = None
            elif self._check(TokenType.IDENTIFIER) and self._current().lexeme == "_":
                self._advance()
                pattern = None
            else:
                pattern = self._parse_expression()

            self._expect(
                TokenType.FAT_ARROW,
                "Expected '=>' after match pattern",
                suggestion="Write match arms as: pattern => statement",
            )
            if self._check(TokenType.NEWLINE):
                arm_body = self._parse_block()
            else:
                arm_body = [self._parse_statement()]
            arms.append(MatchArm(pattern=pattern, body=arm_body, line=arm_tok.line, column=arm_tok.column))
            self._skip_newlines()

        self._expect(TokenType.DEDENT, "Expected end of 'match' block")
        if not arms:
            raise self._error("Match statement must contain at least one arm", match_tok)
        return MatchStmt(line=match_tok.line, column=match_tok.column, subject=subject, arms=arms)

    def _parse_attempt_stmt(self) -> AttemptStmt:
        att_tok = self._expect(TokenType.ATTEMPT, "Expected 'attempt'")
        self._expect(TokenType.COLON, "Expected ':' after 'attempt'")
        try_body = self._parse_block()

        rescue_var: Optional[str] = None
        rescue_body: Optional[List[ASTNode]] = None
        ensure_body: Optional[List[ASTNode]] = None

        self._skip_newlines()
        if self._match(TokenType.RESCUE):
            if self._check(TokenType.IDENTIFIER):
                rescue_var = self._advance().lexeme
                if self._match(TokenType.COLON) and not self._check(TokenType.NEWLINE):
                    # Optional type annotation: `rescue err: Error:`
                    self._parse_type_expr()
                    self._expect(TokenType.COLON, "Expected ':' after rescue error type")
                else:
                    # The ':' was already consumed if `rescue err:`!
                    # Backtrack check: if previous token was COLON, we're ready for block.
                    if self.tokens[self.pos - 1].type != TokenType.COLON:
                        self._expect(TokenType.COLON, "Expected ':' after rescue variable name")
            else:
                self._expect(TokenType.COLON, "Expected ':' after 'rescue'")
            rescue_body = self._parse_block()

        self._skip_newlines()
        if self._match(TokenType.ENSURE):
            self._expect(TokenType.COLON, "Expected ':' after 'ensure'")
            ensure_body = self._parse_block()

        if rescue_body is None and ensure_body is None:
            raise self._error(
                "'attempt' block must be followed by 'rescue:' or 'ensure:'",
                att_tok,
                suggestion="Add a 'rescue err:' block to handle errors or an 'ensure:' block for cleanup.",
            )

        return AttemptStmt(
            line=att_tok.line,
            column=att_tok.column,
            try_body=try_body,
            rescue_var=rescue_var,
            rescue_body=rescue_body,
            ensure_body=ensure_body,
        )

    def _parse_raise_stmt(self) -> RaiseStmt:
        raise_tok = self._expect(TokenType.RAISE, "Expected 'raise'")
        msg_expr = self._parse_expression()
        self._expect_statement_end("Expected newline after 'raise' statement")
        return RaiseStmt(line=raise_tok.line, column=raise_tok.column, message_expr=msg_expr)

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
                raise self._error("Invalid assignment target", op_tok)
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
        expr = self._parse_range()
        while self._check(TokenType.LT, TokenType.LTE, TokenType.GT, TokenType.GTE):
            op = self._advance()
            right = self._parse_range()
            expr = BinaryExpr(line=expr.line, column=expr.column, left=expr, operator=op.lexeme, right=right)
        return expr

    def _parse_range(self) -> ASTNode:
        expr = self._parse_additive()
        if self._check(TokenType.DOT_DOT, TokenType.DOT_DOT_EQ):
            op = self._advance()
            right = self._parse_additive()
            return RangeExpr(
                line=expr.line,
                column=expr.column,
                start=expr,
                end=right,
                inclusive=(op.type == TokenType.DOT_DOT_EQ),
            )
        return expr

    def _parse_additive(self) -> ASTNode:
        expr = self._parse_multiplicative()
        while self._check(TokenType.PLUS, TokenType.MINUS):
            op = self._advance()
            right = self._parse_multiplicative()
            expr = BinaryExpr(line=expr.line, column=expr.column, left=expr, operator=op.lexeme, right=right)
        return expr

    def _parse_multiplicative(self) -> ASTNode:
        expr = self._parse_cast()
        while self._check(TokenType.STAR, TokenType.SLASH, TokenType.PERCENT, TokenType.AT):
            op = self._advance()
            right = self._parse_cast()
            expr = BinaryExpr(line=expr.line, column=expr.column, left=expr, operator=op.lexeme, right=right)
        return expr

    def _parse_cast(self) -> ASTNode:
        expr = self._parse_power()
        while self._match(TokenType.AS):
            target_type = self._parse_type_expr()
            expr = CastExpr(line=expr.line, column=expr.column, expr=expr, target_type=target_type)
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
        if self._check(TokenType.AWAIT):
            op = self._advance()
            operand = self._parse_unary()
            return AwaitExpr(line=op.line, column=op.column, expr=operand)
        if (
            self._check(TokenType.IDENTIFIER)
            and self._current().lexeme == "spawn"
            and self._peek().type in (TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER, TokenType.LPAREN)
        ):
            op = self._advance()
            operand = self._parse_unary()
            return SpawnExpr(line=op.line, column=op.column, expr=operand)
        if (
            self._check(TokenType.IDENTIFIER)
            and self._current().lexeme == "borrow"
            and self._peek().type == TokenType.MUT
        ):
            op = self._advance()
            self._advance()  # consume 'mut'
            operand = self._parse_unary()
            return OwnershipExpr(line=op.line, column=op.column, op="borrow_mut", operand=operand)
        if (
            self._check(TokenType.IDENTIFIER)
            and self._current().lexeme in ("borrow", "own", "share")
            and self._peek().type in (TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER, TokenType.LPAREN, TokenType.STRING_LITERAL)
        ):
            op = self._advance()
            operand = self._parse_unary()
            return OwnershipExpr(line=op.line, column=op.column, op=op.lexeme, operand=operand)
        return self._parse_postfix()

    def _has_generic_call_args(self) -> bool:
        if not self._check(TokenType.LT):
            return False
        depth = 0
        idx = self.pos
        while idx < len(self.tokens):
            t = self.tokens[idx]
            if t.type == TokenType.LT:
                depth += 1
            elif t.type == TokenType.GT:
                depth -= 1
                if depth == 0:
                    return idx + 1 < len(self.tokens) and self.tokens[idx + 1].type == TokenType.LPAREN
            elif t.type not in (TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER, TokenType.COMMA, TokenType.LBRACKET, TokenType.RBRACKET):
                return False
            idx += 1
        return False

    def _parse_postfix(self) -> ASTNode:
        expr = self._parse_primary()
        while True:
            if isinstance(expr, IdentifierExpr) and self._has_generic_call_args():
                # Consume generic type arguments `<T, U>` before `(`
                depth = 0
                while not self._is_at_end():
                    t = self._advance()
                    if t.type == TokenType.LT:
                        depth += 1
                    elif t.type == TokenType.GT:
                        depth -= 1
                        if depth == 0:
                            break
            if self._match(TokenType.LPAREN):
                args: List[CallArg] = []
                self._skip_newlines()
                if not self._check(TokenType.RPAREN):
                    args.append(self._parse_call_arg())
                    while self._match(TokenType.COMMA):
                        self._skip_newlines()
                        if self._check(TokenType.RPAREN):
                            break
                        args.append(self._parse_call_arg())
                self._skip_newlines()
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
            elif self._match(TokenType.QUESTION):
                expr = TryPropagateExpr(line=expr.line, column=expr.column, expr=expr)
            else:
                break
        return expr

    def _parse_call_arg(self) -> CallArg:
        if self._check(TokenType.IDENTIFIER) and self._peek().type in (TokenType.COLON, TokenType.ASSIGN):
            name_tok = self._advance()
            self._advance()  # Consume ':' or '='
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
            self._skip_newlines()
            inner = self._parse_expression()
            self._skip_newlines()
            self._expect(TokenType.RPAREN, "Expected ')' after parenthesized expression")
            return inner

        if self._match(TokenType.LBRACKET):
            elements: List[ASTNode] = []
            self._skip_newlines()
            if not self._check(TokenType.RBRACKET):
                elements.append(self._parse_expression())
                while self._match(TokenType.COMMA):
                    self._skip_newlines()
                    if self._check(TokenType.RBRACKET):
                        break
                    elements.append(self._parse_expression())
            self._skip_newlines()
            self._expect(TokenType.RBRACKET, "Expected ']' at end of list literal")
            return ListExpr(line=tok.line, column=tok.column, elements=elements)

        raise self._error(
            f"Unexpected token {tok.type.value} '{tok.lexeme}' in expression",
            tok,
            suggestion="Check for a missing value, operator, or closing delimiter on this line.",
        )
