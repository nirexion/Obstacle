use crate::ast::{
    CallArg, EngineProp, Expr, FieldDecl, IfBranch, LiteralValue, MatchArm, Param, Program, Stmt,
    TypeAnnotation,
};
use crate::diagnostics::{CompilerDiagnostic, DiagnosticPhase};
use crate::lexer::{Token, TokenType};

pub struct Parser {
    tokens: Vec<Token>,
    pos: usize,
    source_lines: Vec<String>,
    filename: String,
}

impl Parser {
    pub fn new(tokens: Vec<Token>, source: &str, filename: impl Into<String>) -> Self {
        let normalized = source.replace("\r\n", "\n").replace('\r', "\n");
        let source_lines = normalized.split('\n').map(|s| s.to_string()).collect();
        Self {
            tokens,
            pos: 0,
            source_lines,
            filename: filename.into(),
        }
    }

    fn current(&self) -> &Token {
        &self.tokens[self.pos.min(self.tokens.len() - 1)]
    }

    fn peek(&self, offset: usize) -> &Token {
        &self.tokens[(self.pos + offset).min(self.tokens.len() - 1)]
    }

    fn advance(&mut self) -> Token {
        let tok = self.current().clone();
        if self.pos + 1 < self.tokens.len() {
            self.pos += 1;
        }
        tok
    }

    fn check(&self, kind: TokenType) -> bool {
        self.current().kind == kind
    }

    fn match_token(&mut self, kind: TokenType) -> Option<Token> {
        if self.check(kind) {
            Some(self.advance())
        } else {
            None
        }
    }

    fn source_line(&self, line: usize) -> Option<String> {
        if line >= 1 && line <= self.source_lines.len() {
            Some(self.source_lines[line - 1].clone())
        } else {
            None
        }
    }

    fn error_at(&self, tok: &Token, msg: impl Into<String>) -> CompilerDiagnostic {
        CompilerDiagnostic::new(
            DiagnosticPhase::Parse,
            msg,
            &self.filename,
            tok.line,
            tok.column,
            self.source_line(tok.line),
        )
    }

    fn expect(&mut self, kind: TokenType, msg: &str) -> Result<Token, CompilerDiagnostic> {
        if self.check(kind) {
            Ok(self.advance())
        } else {
            let cur = self.current();
            Err(self.error_at(
                cur,
                format!("{} (found {} '{}')", msg, cur.kind.as_str(), cur.value),
            ))
        }
    }

    fn skip_newlines(&mut self) {
        while self.check(TokenType::NEWLINE) {
            self.advance();
        }
    }

    fn expect_ident_or_keyword_name(&mut self, msg: &str) -> Result<Token, CompilerDiagnostic> {
        let cur = self.current().clone();
        if cur.kind == TokenType::IDENT || cur.kind.is_contextual_name() {
            self.advance();
            Ok(cur)
        } else {
            Err(self.error_at(
                &cur,
                format!("{} (found {} '{}')", msg, cur.kind.as_str(), cur.value),
            ))
        }
    }

    pub fn parse(&mut self) -> Result<Program, CompilerDiagnostic> {
        self.skip_newlines();
        let mut module_name: Option<String> = None;

        if self.match_token(TokenType::MODULE).is_some() {
            let name_tok =
                self.expect_ident_or_keyword_name("Expected module name after 'module'")?;
            let mut mod_parts = vec![name_tok.value];
            while self.match_token(TokenType::DOT).is_some() {
                let p = self
                    .expect_ident_or_keyword_name("Expected identifier after '.' in module name")?;
                mod_parts.push(p.value);
            }
            module_name = Some(mod_parts.join("."));
            if !self.check(TokenType::EOF) {
                self.expect(
                    TokenType::NEWLINE,
                    "Expected newline after module declaration",
                )?;
            }
            self.skip_newlines();
        }

        let mut statements = Vec::new();
        while !self.check(TokenType::EOF) {
            statements.push(self.parse_statement()?);
            self.skip_newlines();
        }

        Ok(Program {
            module_name,
            statements,
            line: 1,
            column: 1,
        })
    }

    fn parse_statement(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let cur = self.current().clone();
        match cur.kind {
            TokenType::IMPORT => self.parse_import_decl(),
            TokenType::STORE | TokenType::SEAL | TokenType::LET | TokenType::MUT => {
                self.parse_var_decl()
            }
            TokenType::CHANGE => self.parse_change_decl_or_assign(),
            TokenType::WHEN | TokenType::IF => self.parse_if_or_when_stmt(),
            TokenType::MATCH => self.parse_match_stmt(),
            TokenType::LOOP => self.parse_loop_stmt(),
            TokenType::FOR => self.parse_for_stmt(),
            TokenType::WHILE => self.parse_while_stmt(),
            TokenType::BREAK => {
                let tok = self.advance();
                self.consume_stmt_end("Expected newline after 'break'")?;
                Ok(Stmt::BreakStmt {
                    line: tok.line,
                    column: tok.column,
                })
            }
            TokenType::CONTINUE => {
                let tok = self.advance();
                self.consume_stmt_end("Expected newline after 'continue'")?;
                Ok(Stmt::ContinueStmt {
                    line: tok.line,
                    column: tok.column,
                })
            }
            TokenType::EXPORT
            | TokenType::PRIVATE
            | TokenType::ASYNC
            | TokenType::INLINE
            | TokenType::NATIVE
            | TokenType::ACTION
            | TokenType::FN => self.parse_fn_or_action_decl(),
            TokenType::RETURN => self.parse_return_stmt(),
            TokenType::ATTEMPT => self.parse_attempt_stmt(),
            TokenType::RAISE => self.parse_raise_stmt(),
            TokenType::RELEASE => self.parse_release_stmt(),
            TokenType::PARALLEL | TokenType::UNSAFE => self.parse_special_block_stmt(),
            TokenType::DATA
            | TokenType::TYPE
            | TokenType::STRUCT
            | TokenType::INTERFACE
            | TokenType::IMPLEMENT
            | TokenType::GENERIC => self.parse_type_or_trait_decl(),
            TokenType::WORLD
            | TokenType::AGENT
            | TokenType::NETWORK
            | TokenType::MODEL
            | TokenType::ENTITY
            | TokenType::SCENE
            | TokenType::SYSTEM
            | TokenType::ON
            | TokenType::NPC => {
                // Model can be either `model Name:` with typed fields (v0.1) or structured AI declaration
                if cur.kind == TokenType::MODEL {
                    self.parse_model_or_engine_decl()
                } else {
                    self.parse_engine_decl()
                }
            }
            _ => self.parse_assign_or_expr_stmt(),
        }
    }

    fn consume_stmt_end(&mut self, msg: &str) -> Result<(), CompilerDiagnostic> {
        if !self.check(TokenType::EOF) && !self.check(TokenType::DEDENT) {
            self.expect(TokenType::NEWLINE, msg)?;
        }
        Ok(())
    }

    fn parse_import_decl(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let kw = self.advance();
        let first = self.expect_ident_or_keyword_name("Expected module name after 'import'")?;
        let mut parts = vec![first.value];
        while self.match_token(TokenType::DOT).is_some() {
            let part =
                self.expect_ident_or_keyword_name("Expected identifier after '.' in import path")?;
            parts.push(part.value);
        }
        self.consume_stmt_end("Expected newline after import declaration")?;
        Ok(Stmt::ImportDecl {
            module_path: parts.join("."),
            line: kw.line,
            column: kw.column,
        })
    }

    fn parse_var_decl(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let kw = self.advance();
        let mutable = matches!(kw.kind, TokenType::CHANGE | TokenType::MUT);
        let is_const = kw.kind == TokenType::SEAL;
        let name_tok = self.expect_ident_or_keyword_name("Expected variable identifier")?;

        let mut type_ann = None;
        if self.match_token(TokenType::COLON).is_some() {
            type_ann = Some(self.parse_type_annotation()?);
        }

        self.expect(TokenType::ASSIGN, "Expected '=' in variable declaration")?;
        let init = self.parse_expression()?;
        self.consume_stmt_end("Expected newline after variable declaration")?;

        Ok(Stmt::VarDecl {
            decl_keyword: kw.value,
            name: name_tok.value,
            mutable,
            is_const,
            type_annotation: type_ann,
            initializer: init,
            line: kw.line,
            column: kw.column,
        })
    }

    /// Parses `change <ident>: <Type> = <expr>` (declaration),
    /// `change <ident> = <expr>` (declaration if new, mutation if existing),
    /// or `change <target> += <expr>` (compound assignment / member mutation).
    fn parse_change_decl_or_assign(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let kw = self.advance(); // consume 'change'

        // Check if it looks like `<ident> : <Type> = <expr>`
        if (self.current().kind == TokenType::IDENT || self.current().kind.is_contextual_name())
            && self.peek(1).kind == TokenType::COLON
        {
            let name_tok = self.advance();
            self.advance(); // consume ':'
            let type_ann = self.parse_type_annotation()?;
            self.expect(
                TokenType::ASSIGN,
                "Expected '=' in 'change' variable declaration",
            )?;
            let init = self.parse_expression()?;
            self.consume_stmt_end("Expected newline after 'change' declaration")?;
            return Ok(Stmt::VarDecl {
                decl_keyword: "change".to_string(),
                name: name_tok.value,
                mutable: true,
                is_const: false,
                type_annotation: Some(type_ann),
                initializer: init,
                line: kw.line,
                column: kw.column,
            });
        }

        // Check if it's `<ident> = <expr>` (could be initial inferred declaration or reassignment)
        if (self.current().kind == TokenType::IDENT || self.current().kind.is_contextual_name())
            && self.peek(1).kind == TokenType::ASSIGN
        {
            let name_tok = self.advance();
            self.advance(); // consume '='
            let init = self.parse_expression()?;
            self.consume_stmt_end("Expected newline after 'change' statement")?;
            return Ok(Stmt::VarDecl {
                decl_keyword: "change".to_string(),
                name: name_tok.value,
                mutable: true,
                is_const: false,
                type_annotation: None,
                initializer: init,
                line: kw.line,
                column: kw.column,
            });
        }

        // Otherwise parse general target expression (`change x += 1`, `change obj.field = 5`, `change arr[0] = 1`)
        let target = self.parse_postfix()?;
        let op_tok = self.current().clone();
        if !matches!(
            op_tok.kind,
            TokenType::ASSIGN
                | TokenType::PLUS_ASSIGN
                | TokenType::MINUS_ASSIGN
                | TokenType::STAR_ASSIGN
                | TokenType::SLASH_ASSIGN
        ) {
            return Err(self.error_at(
                &op_tok,
                "Expected assignment operator ('=', '+=', '-=', '*=', '/=') in 'change' statement",
            ));
        }
        self.advance();
        let rhs = self.parse_expression()?;
        self.consume_stmt_end("Expected newline after 'change' assignment")?;
        Ok(Stmt::AssignStmt {
            is_change_kw: true,
            target,
            op: op_tok.value,
            value: rhs,
            line: kw.line,
            column: kw.column,
        })
    }

    pub fn parse_type_annotation(&mut self) -> Result<TypeAnnotation, CompilerDiagnostic> {
        // Handle shape bracket `[Batch, 3, 224, 224]` inside Tensor type arguments
        if let Some(lb) = self.match_token(TokenType::LBRACKET) {
            let mut shape_args = Vec::new();
            if !self.check(TokenType::RBRACKET) {
                shape_args.push(self.parse_type_arg()?);
                while self.match_token(TokenType::COMMA).is_some() {
                    shape_args.push(self.parse_type_arg()?);
                }
            }
            self.expect(
                TokenType::RBRACKET,
                "Expected ']' closing shape specification",
            )?;
            return Ok(TypeAnnotation {
                name: "__Shape__".to_string(),
                type_args: shape_args,
                bracket_style: '[',
                line: lb.line,
                column: lb.column,
            });
        }

        let base_tok = self.expect_ident_or_keyword_name("Expected type name")?;
        let mut type_args = Vec::new();
        let mut bracket_style = '<';

        if self.match_token(TokenType::LT).is_some() {
            bracket_style = '<';
            type_args.push(self.parse_type_arg()?);
            while self.match_token(TokenType::COMMA).is_some() {
                type_args.push(self.parse_type_arg()?);
            }
            self.expect_closing_type_gt()?;
        } else if self.match_token(TokenType::LBRACKET).is_some() {
            bracket_style = '[';
            type_args.push(self.parse_type_arg()?);
            while self.match_token(TokenType::COMMA).is_some() {
                type_args.push(self.parse_type_arg()?);
            }
            self.expect(
                TokenType::RBRACKET,
                "Expected ']' closing generic type parameter",
            )?;
        }

        Ok(TypeAnnotation {
            name: base_tok.value,
            type_args,
            bracket_style,
            line: base_tok.line,
            column: base_tok.column,
        })
    }

    fn parse_type_arg(&mut self) -> Result<TypeAnnotation, CompilerDiagnostic> {
        if self.check(TokenType::INT_LIT) {
            let num_tok = self.advance();
            return Ok(TypeAnnotation::simple(
                num_tok.value,
                num_tok.line,
                num_tok.column,
            ));
        }
        self.parse_type_annotation()
    }

    /// Handles closing `>` in nested generics (including splitting `>>` token if nested `Option<Vector<Float32, 3>>`).
    fn expect_closing_type_gt(&mut self) -> Result<(), CompilerDiagnostic> {
        if self.check(TokenType::GT) {
            self.advance();
            Ok(())
        } else if self.check(TokenType::SHR) {
            // Split `>>` in nested generic into a single `>` by mutating current token in place
            let idx = self.pos.min(self.tokens.len() - 1);
            self.tokens[idx].kind = TokenType::GT;
            self.tokens[idx].value = ">".to_string();
            Ok(())
        } else {
            let cur = self.current();
            Err(self.error_at(
                cur,
                format!(
                    "Expected '>' closing generic type parameter (found {} '{}')",
                    cur.kind.as_str(),
                    cur.value
                ),
            ))
        }
    }

    fn parse_generic_param_names(&mut self) -> Result<Vec<String>, CompilerDiagnostic> {
        let mut params = Vec::new();
        if self.match_token(TokenType::LT).is_some() {
            let first =
                self.expect_ident_or_keyword_name("Expected generic type parameter name")?;
            params.push(first.value);
            while self.match_token(TokenType::COMMA).is_some() {
                let next =
                    self.expect_ident_or_keyword_name("Expected generic type parameter name")?;
                params.push(next.value);
            }
            self.expect_closing_type_gt()?;
        }
        Ok(params)
    }

    fn parse_assign_or_expr_stmt(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let expr = self.parse_expression()?;
        let cur = self.current().clone();
        if matches!(
            cur.kind,
            TokenType::ASSIGN
                | TokenType::PLUS_ASSIGN
                | TokenType::MINUS_ASSIGN
                | TokenType::STAR_ASSIGN
                | TokenType::SLASH_ASSIGN
        ) {
            let op_tok = self.advance();
            if !matches!(
                expr,
                Expr::Identifier { .. } | Expr::Member { .. } | Expr::Index { .. }
            ) {
                return Err(self.error_at(&op_tok, "Invalid assignment target"));
            }
            let rhs = self.parse_expression()?;
            self.consume_stmt_end("Expected newline after assignment")?;
            let line = expr.line();
            let col = expr.column();
            return Ok(Stmt::AssignStmt {
                is_change_kw: false,
                target: expr,
                op: op_tok.value,
                value: rhs,
                line,
                column: col,
            });
        }

        self.consume_stmt_end("Expected newline after statement")?;
        let line = expr.line();
        let col = expr.column();
        Ok(Stmt::ExprStmt {
            expression: expr,
            line,
            column: col,
        })
    }

    fn parse_block(&mut self) -> Result<Vec<Stmt>, CompilerDiagnostic> {
        self.expect(TokenType::COLON, "Expected ':' before indented block")?;
        self.expect(TokenType::NEWLINE, "Expected newline after ':'")?;
        self.skip_newlines();
        self.expect(TokenType::INDENT, "Expected indented block (4 spaces)")?;
        self.skip_newlines();

        let mut stmts = Vec::new();
        while !self.check(TokenType::DEDENT) && !self.check(TokenType::EOF) {
            stmts.push(self.parse_statement()?);
            self.skip_newlines();
        }
        self.expect(TokenType::DEDENT, "Expected block dedent")?;
        Ok(stmts)
    }

    fn parse_if_or_when_stmt(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let kw_tok = self.advance(); // 'when' or 'if'
        let cond = self.parse_expression()?;
        let body = self.parse_block()?;
        let mut branches = vec![IfBranch {
            condition: cond,
            body,
            line: kw_tok.line,
            column: kw_tok.column,
        }];
        self.skip_newlines();

        loop {
            if self.check(TokenType::ELIF) {
                let elif_tok = self.advance();
                let elif_cond = self.parse_expression()?;
                let elif_body = self.parse_block()?;
                branches.push(IfBranch {
                    condition: elif_cond,
                    body: elif_body,
                    line: elif_tok.line,
                    column: elif_tok.column,
                });
                self.skip_newlines();
            } else if self.check(TokenType::OTHERWISE) && self.peek(1).kind == TokenType::WHEN {
                let ow_tok = self.advance(); // 'otherwise'
                self.advance(); // 'when'
                let ow_cond = self.parse_expression()?;
                let ow_body = self.parse_block()?;
                branches.push(IfBranch {
                    condition: ow_cond,
                    body: ow_body,
                    line: ow_tok.line,
                    column: ow_tok.column,
                });
                self.skip_newlines();
            } else {
                break;
            }
        }

        let mut else_body = None;
        if self.match_token(TokenType::OTHERWISE).is_some()
            || self.match_token(TokenType::ELSE).is_some()
        {
            else_body = Some(self.parse_block()?);
        }

        Ok(Stmt::IfStmt {
            keyword: kw_tok.value,
            branches,
            else_body,
            line: kw_tok.line,
            column: kw_tok.column,
        })
    }

    fn parse_match_stmt(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let m_tok = self.advance(); // 'match'
        let subject = self.parse_expression()?;
        self.expect(TokenType::COLON, "Expected ':' after match expression")?;
        self.expect(
            TokenType::NEWLINE,
            "Expected newline after ':' in match statement",
        )?;
        self.skip_newlines();
        self.expect(TokenType::INDENT, "Expected indented match arms")?;
        self.skip_newlines();

        let mut arms = Vec::new();
        while !self.check(TokenType::DEDENT) && !self.check(TokenType::EOF) {
            let arm_tok = self.current().clone();
            let pattern = if self.match_token(TokenType::OTHERWISE).is_some()
                || self.match_token(TokenType::ELSE).is_some()
            {
                None
            } else if self.check(TokenType::IDENT) && self.current().value == "_" {
                self.advance();
                None
            } else {
                Some(self.parse_expression()?)
            };

            let body = if self.match_token(TokenType::FAT_ARROW).is_some()
                || self.match_token(TokenType::ARROW).is_some()
            {
                if self.check(TokenType::NEWLINE) {
                    self.advance();
                    self.skip_newlines();
                    self.expect(TokenType::INDENT, "Expected indented block after '=>'")?;
                    self.skip_newlines();
                    let mut stmts = Vec::new();
                    while !self.check(TokenType::DEDENT) && !self.check(TokenType::EOF) {
                        stmts.push(self.parse_statement()?);
                        self.skip_newlines();
                    }
                    self.expect(TokenType::DEDENT, "Expected dedent after match arm block")?;
                    stmts
                } else {
                    vec![self.parse_statement()?]
                }
            } else {
                self.parse_block()?
            };

            arms.push(MatchArm {
                pattern,
                body,
                line: arm_tok.line,
                column: arm_tok.column,
            });
            self.skip_newlines();
        }
        self.expect(TokenType::DEDENT, "Expected dedent after match arms")?;

        Ok(Stmt::MatchStmt {
            subject,
            arms,
            line: m_tok.line,
            column: m_tok.column,
        })
    }

    fn parse_loop_stmt(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let l_tok = self.advance();
        let body = self.parse_block()?;
        Ok(Stmt::LoopStmt {
            body,
            line: l_tok.line,
            column: l_tok.column,
        })
    }

    fn parse_for_stmt(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let for_tok = self.advance();
        let iter_tok =
            self.expect_ident_or_keyword_name("Expected loop variable name after 'for'")?;
        self.expect(TokenType::IN, "Expected 'in' after loop variable")?;
        let iterable = self.parse_expression()?;
        let body = self.parse_block()?;
        Ok(Stmt::ForStmt {
            iterator_name: iter_tok.value,
            iterable,
            body,
            line: for_tok.line,
            column: for_tok.column,
        })
    }

    fn parse_while_stmt(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let w_tok = self.advance();
        let cond = self.parse_expression()?;
        let body = self.parse_block()?;
        Ok(Stmt::WhileStmt {
            condition: cond,
            body,
            line: w_tok.line,
            column: w_tok.column,
        })
    }

    fn parse_fn_or_action_decl(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let start_tok = self.current().clone();
        let mut visibility = "public".to_string();
        let mut is_async = false;
        let mut is_inline = false;
        let mut is_native = false;

        loop {
            if self.match_token(TokenType::EXPORT).is_some() {
                visibility = "export".to_string();
            } else if self.match_token(TokenType::PRIVATE).is_some() {
                visibility = "private".to_string();
            } else if self.match_token(TokenType::ASYNC).is_some() {
                is_async = true;
            } else if self.match_token(TokenType::INLINE).is_some() {
                is_inline = true;
            } else if self.match_token(TokenType::NATIVE).is_some() {
                is_native = true;
            } else {
                break;
            }
        }

        let fn_tok = if self.check(TokenType::ACTION) || self.check(TokenType::FN) {
            self.advance()
        } else {
            return Err(self.error_at(
                self.current(),
                "Expected 'action' or 'fn' keyword in function declaration",
            ));
        };

        let name_tok =
            self.expect_ident_or_keyword_name("Expected function name after 'action'/'fn'")?;
        let generic_params = self.parse_generic_param_names()?;
        self.expect(TokenType::LPAREN, "Expected '(' after function name")?;

        let mut params = Vec::new();
        if !self.check(TokenType::RPAREN) {
            params.push(self.parse_param()?);
            while self.match_token(TokenType::COMMA).is_some() {
                params.push(self.parse_param()?);
            }
        }
        self.expect(TokenType::RPAREN, "Expected ')' after parameter list")?;

        let mut return_type = None;
        if self.match_token(TokenType::ARROW).is_some() {
            return_type = Some(self.parse_type_annotation()?);
        }

        // Native declarations or interface signatures can omit the indented body if no ':' follows
        let body = if self.check(TokenType::COLON) {
            self.parse_block()?
        } else {
            self.consume_stmt_end("Expected ':' or newline after signature")?;
            Vec::new()
        };

        Ok(Stmt::FnDecl {
            decl_keyword: fn_tok.value,
            visibility,
            is_async,
            is_inline,
            is_native,
            name: name_tok.value,
            generic_params,
            params,
            return_type,
            body,
            line: start_tok.line,
            column: start_tok.column,
        })
    }

    fn parse_param(&mut self) -> Result<Param, CompilerDiagnostic> {
        let p_tok = self.expect_ident_or_keyword_name("Expected parameter name")?;
        let t_ann = if self.match_token(TokenType::COLON).is_some() {
            self.parse_type_annotation()?
        } else {
            TypeAnnotation::simple("Any", p_tok.line, p_tok.column)
        };
        Ok(Param {
            name: p_tok.value,
            type_annotation: t_ann,
            line: p_tok.line,
            column: p_tok.column,
        })
    }

    fn parse_return_stmt(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let ret_tok = self.advance();
        if self.check(TokenType::NEWLINE)
            || self.check(TokenType::DEDENT)
            || self.check(TokenType::EOF)
        {
            self.match_token(TokenType::NEWLINE);
            return Ok(Stmt::ReturnStmt {
                value: None,
                line: ret_tok.line,
                column: ret_tok.column,
            });
        }
        let val = self.parse_expression()?;
        self.consume_stmt_end("Expected newline after return statement")?;
        Ok(Stmt::ReturnStmt {
            value: Some(val),
            line: ret_tok.line,
            column: ret_tok.column,
        })
    }

    fn parse_attempt_stmt(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let att_tok = self.advance(); // 'attempt'
        let try_body = self.parse_block()?;
        self.skip_newlines();

        self.expect(
            TokenType::RESCUE,
            "Expected 'rescue' block after 'attempt' block",
        )?;
        let mut error_ident = None;
        if !self.check(TokenType::COLON) {
            let err_tok = self.expect_ident_or_keyword_name(
                "Expected error variable identifier after 'rescue'",
            )?;
            error_ident = Some(err_tok.value);
        }
        let rescue_body = self.parse_block()?;
        self.skip_newlines();

        let mut ensure_body = None;
        if self.match_token(TokenType::ENSURE).is_some() {
            ensure_body = Some(self.parse_block()?);
        }

        Ok(Stmt::AttemptStmt {
            try_body,
            error_ident,
            rescue_body,
            ensure_body,
            line: att_tok.line,
            column: att_tok.column,
        })
    }

    fn parse_raise_stmt(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let r_tok = self.advance();
        let err_expr = self.parse_expression()?;
        self.consume_stmt_end("Expected newline after 'raise' statement")?;
        Ok(Stmt::RaiseStmt {
            error_expr: err_expr,
            line: r_tok.line,
            column: r_tok.column,
        })
    }

    fn parse_release_stmt(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let rel_tok = self.advance();
        let target_tok = self.expect_ident_or_keyword_name(
            "Expected resource variable identifier after 'release'",
        )?;
        self.consume_stmt_end("Expected newline after 'release' statement")?;
        Ok(Stmt::ReleaseStmt {
            target_name: target_tok.value,
            line: rel_tok.line,
            column: rel_tok.column,
        })
    }

    fn parse_special_block_stmt(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let kw = self.advance(); // 'parallel' or 'unsafe'
        let body = self.parse_block()?;
        Ok(Stmt::BlockStmt {
            block_kind: kw.value,
            body,
            line: kw.line,
            column: kw.column,
        })
    }

    fn parse_type_or_trait_decl(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let mut kw = self.advance();
        if kw.kind == TokenType::GENERIC
            && matches!(
                self.current().kind,
                TokenType::DATA | TokenType::TYPE | TokenType::STRUCT | TokenType::INTERFACE
            )
        {
            kw = self.advance();
        }
        let name_tok =
            self.expect_ident_or_keyword_name("Expected type or interface identifier")?;
        let generic_params = self.parse_generic_param_names()?;

        let mut target_type = None;
        if kw.kind == TokenType::IMPLEMENT && self.match_token(TokenType::FOR).is_some() {
            let t_tok =
                self.expect_ident_or_keyword_name("Expected target type name after 'for'")?;
            let _ = self.parse_generic_param_names()?;
            target_type = Some(t_tok.value);
        }

        self.expect(
            TokenType::COLON,
            "Expected ':' after type/interface declaration header",
        )?;
        self.expect(TokenType::NEWLINE, "Expected newline after ':'")?;
        self.skip_newlines();
        self.expect(
            TokenType::INDENT,
            "Expected indented body inside type/interface declaration",
        )?;
        self.skip_newlines();

        let mut fields = Vec::new();
        let mut methods = Vec::new();

        while !self.check(TokenType::DEDENT) && !self.check(TokenType::EOF) {
            if matches!(
                self.current().kind,
                TokenType::ACTION
                    | TokenType::FN
                    | TokenType::ASYNC
                    | TokenType::EXPORT
                    | TokenType::PRIVATE
                    | TokenType::INLINE
                    | TokenType::NATIVE
            ) {
                methods.push(self.parse_fn_or_action_decl()?);
            } else {
                let f_tok =
                    self.expect_ident_or_keyword_name("Expected field name or 'action' method")?;
                self.expect(TokenType::COLON, "Expected ':' after field name")?;
                let f_type = self.parse_type_annotation()?;
                self.consume_stmt_end("Expected newline after field declaration")?;
                fields.push(FieldDecl {
                    name: f_tok.value,
                    type_annotation: f_type,
                    line: f_tok.line,
                    column: f_tok.column,
                });
            }
            self.skip_newlines();
        }
        self.expect(
            TokenType::DEDENT,
            "Expected dedent after type/interface body",
        )?;

        Ok(Stmt::TypeDecl {
            decl_kind: kw.value,
            name: name_tok.value,
            target_type,
            generic_params,
            fields,
            methods,
            line: kw.line,
            column: kw.column,
        })
    }

    /// Disambiguates `model Name:` between v0.1 typed field declaration (`weights: Tensor`)
    /// and v1.0 AI engine declaration.
    fn parse_model_or_engine_decl(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let saved = self.pos;
        if let Ok(type_stmt) = self.parse_type_or_trait_decl() {
            return Ok(type_stmt);
        }
        self.pos = saved;
        self.parse_engine_decl()
    }

    fn parse_engine_decl(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let kw = self.advance();
        let name_tok = self.expect_ident_or_keyword_name(
            "Expected identifier after engine/AI declaration keyword",
        )?;
        let mut properties = Vec::new();

        // Allow bare `scene MainScene` on a single line without block
        if kw.kind == TokenType::SCENE
            && (self.check(TokenType::NEWLINE) || self.check(TokenType::EOF))
        {
            self.match_token(TokenType::NEWLINE);
            return Ok(Stmt::EngineDecl {
                decl_kind: kw.value,
                name: name_tok.value,
                properties,
                line: kw.line,
                column: kw.column,
            });
        }

        if self.match_token(TokenType::LBRACE).is_some() {
            while !self.check(TokenType::RBRACE) && !self.check(TokenType::EOF) {
                self.skip_newlines();
                if self.check(TokenType::RBRACE) {
                    break;
                }
                let key_tok =
                    self.expect_ident_or_keyword_name("Expected property key inside declaration")?;
                self.expect(TokenType::COLON, "Expected ':' after property key")?;
                let val_expr = self.parse_expression()?;
                properties.push(EngineProp {
                    key: key_tok.value,
                    value: val_expr,
                    line: key_tok.line,
                    column: key_tok.column,
                });
                self.match_token(TokenType::COMMA);
                self.skip_newlines();
            }
            self.expect(TokenType::RBRACE, "Expected '}' closing declaration block")?;
            self.match_token(TokenType::NEWLINE);
        } else {
            self.expect(
                TokenType::COLON,
                "Expected '{' or ':' after declaration name",
            )?;
            self.expect(TokenType::NEWLINE, "Expected newline after ':'")?;
            self.skip_newlines();
            self.expect(
                TokenType::INDENT,
                "Expected indented properties inside declaration",
            )?;
            self.skip_newlines();
            self.parse_structured_engine_entries("", &mut properties)?;
            self.expect(TokenType::DEDENT, "Expected dedent after declaration block")?;
        }

        Ok(Stmt::EngineDecl {
            decl_kind: kw.value,
            name: name_tok.value,
            properties,
            line: kw.line,
            column: kw.column,
        })
    }

    fn parse_structured_engine_entries(
        &mut self,
        prefix: &str,
        properties: &mut Vec<EngineProp>,
    ) -> Result<(), CompilerDiagnostic> {
        let mut allowed_items: Vec<Expr> = Vec::new();
        let mut allowed_line = 0;
        let mut allowed_col = 0;

        while !self.check(TokenType::DEDENT) && !self.check(TokenType::EOF) {
            self.skip_newlines();
            if self.check(TokenType::DEDENT) || self.check(TokenType::EOF) {
                break;
            }

            // 1. `allow <capability>` inside capabilities block
            if self.check(TokenType::ALLOW) {
                let allow_tok = self.advance();
                if allowed_line == 0 {
                    allowed_line = allow_tok.line;
                    allowed_col = allow_tok.column;
                }
                let cap_tok = self
                    .expect_ident_or_keyword_name("Expected capability identifier after 'allow'")?;
                allowed_items.push(Expr::Identifier {
                    name: cap_tok.value,
                    line: cap_tok.line,
                    column: cap_tok.column,
                });
                self.consume_stmt_end("Expected newline after 'allow' directive")?;
                self.skip_newlines();
                continue;
            }

            // 2. `scene <SceneName>` directive inside world block
            if self.check(TokenType::SCENE) && self.peek(1).kind != TokenType::COLON {
                let sc_tok = self.advance();
                let sc_name =
                    self.expect_ident_or_keyword_name("Expected scene name after 'scene'")?;
                let key = if prefix.is_empty() {
                    "scene".to_string()
                } else {
                    format!("{}.scene", prefix)
                };
                properties.push(EngineProp {
                    key,
                    value: Expr::Identifier {
                        name: sc_name.value,
                        line: sc_name.line,
                        column: sc_name.column,
                    },
                    line: sc_tok.line,
                    column: sc_tok.column,
                });
                self.consume_stmt_end("Expected newline after 'scene' directive")?;
                self.skip_newlines();
                continue;
            }

            // 3. `component <CompName>:` block inside entity block
            if self.check(TokenType::COMPONENT) && self.peek(1).kind != TokenType::COLON {
                self.advance(); // consume 'component'
                let comp_name =
                    self.expect_ident_or_keyword_name("Expected component name after 'component'")?;
                self.expect(TokenType::COLON, "Expected ':' after component name")?;
                self.expect(TokenType::NEWLINE, "Expected newline after ':'")?;
                self.skip_newlines();
                self.expect(TokenType::INDENT, "Expected indented component properties")?;
                self.skip_newlines();
                let new_prefix = if prefix.is_empty() {
                    format!("component.{}", comp_name.value)
                } else {
                    format!("{}.component.{}", prefix, comp_name.value)
                };
                self.parse_structured_engine_entries(&new_prefix, properties)?;
                self.expect(TokenType::DEDENT, "Expected dedent after component block")?;
                self.skip_newlines();
                continue;
            }

            // 4. `<key>:` followed by either nested indented block OR value/type on the same line
            if (self.current().kind == TokenType::IDENT || self.current().kind.is_contextual_name())
                && self.peek(1).kind == TokenType::COLON
            {
                let key_tok = self.advance();
                self.advance(); // consume ':'
                let full_key = if prefix.is_empty() {
                    key_tok.value.clone()
                } else {
                    format!("{}.{}", prefix, key_tok.value)
                };

                if self.check(TokenType::NEWLINE) {
                    self.advance();
                    self.skip_newlines();
                    self.expect(
                        TokenType::INDENT,
                        "Expected indented block after section header",
                    )?;
                    self.skip_newlines();
                    self.parse_structured_engine_entries(&full_key, properties)?;
                    self.expect(TokenType::DEDENT, "Expected dedent after nested section")?;
                    self.skip_newlines();
                    continue;
                }

                // Value on same line: could be an expression (e.g. `Vector<Float32, 3>(0, 0, 0)`)
                // OR a pure type specification (e.g. `Tensor<Float32, [Batch, 3, 224, 224]>`)
                let val_expr = self.parse_engine_property_value()?;
                self.consume_stmt_end("Expected newline after property")?;
                properties.push(EngineProp {
                    key: full_key,
                    value: val_expr,
                    line: key_tok.line,
                    column: key_tok.column,
                });
                self.skip_newlines();
                continue;
            }

            // 5. Bare expression inside a block (e.g., `goal:\n    research("Artificial intelligence")`)
            let expr = self.parse_expression()?;
            let key = if prefix.is_empty() {
                "directive".to_string()
            } else {
                prefix.to_string()
            };
            let line = expr.line();
            let col = expr.column();
            self.consume_stmt_end("Expected newline after directive expression")?;
            properties.push(EngineProp {
                key,
                value: expr,
                line,
                column: col,
            });
            self.skip_newlines();
        }

        if !allowed_items.is_empty() {
            let key = if prefix.is_empty() {
                "capabilities".to_string()
            } else {
                prefix.to_string()
            };
            properties.push(EngineProp {
                key,
                value: Expr::List {
                    elements: allowed_items,
                    line: allowed_line,
                    column: allowed_col,
                },
                line: allowed_line,
                column: allowed_col,
            });
        }

        Ok(())
    }

    /// Parses either a standard expression (including generic constructor calls like `Vector<Float32, 3>(0, 0, 0)`)
    /// or a pure parameterized type specification (like `Tensor<Float32, [Batch, 3, 224, 224]>`).
    fn parse_engine_property_value(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let saved = self.pos;
        if let Ok(ta) = self.parse_type_annotation() {
            if (self.check(TokenType::NEWLINE)
                || self.check(TokenType::DEDENT)
                || self.check(TokenType::EOF))
                && !ta.type_args.is_empty()
            {
                return Ok(Expr::Literal {
                    value: LiteralValue::Str(ta.display_name()),
                    type_name: "Text".to_string(),
                    line: ta.line,
                    column: ta.column,
                });
            }
        }
        self.pos = saved;
        self.parse_expression()
    }

    // ========================================================================
    // Expressions (14 Precedence Levels per OBSTACLE v1.0 Specification)
    // ========================================================================

    pub fn parse_expression(&mut self) -> Result<Expr, CompilerDiagnostic> {
        self.parse_pipeline()
    }

    // Level 1: Pipeline `|>` (Left-associative)
    fn parse_pipeline(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let mut left = self.parse_coalesce()?;
        while let Some(op_tok) = self.match_token(TokenType::PIPE_GT) {
            let right = self.parse_coalesce()?;
            left = Expr::Binary {
                op: "|>".to_string(),
                left: Box::new(left),
                right: Box::new(right),
                line: op_tok.line,
                column: op_tok.column,
            };
        }
        Ok(left)
    }

    // Level 2: Null-coalescing `??` (Right-associative)
    fn parse_coalesce(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let left = self.parse_or()?;
        if let Some(op_tok) = self.match_token(TokenType::COALESCE) {
            let right = self.parse_coalesce()?;
            return Ok(Expr::Binary {
                op: "??".to_string(),
                left: Box::new(left),
                right: Box::new(right),
                line: op_tok.line,
                column: op_tok.column,
            });
        }
        Ok(left)
    }

    // Level 3: Logical OR `or`
    fn parse_or(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let mut left = self.parse_and()?;
        while let Some(op_tok) = self.match_token(TokenType::OR) {
            let right = self.parse_and()?;
            left = Expr::Binary {
                op: "or".to_string(),
                left: Box::new(left),
                right: Box::new(right),
                line: op_tok.line,
                column: op_tok.column,
            };
        }
        Ok(left)
    }

    // Level 4: Logical AND `and`
    fn parse_and(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let mut left = self.parse_not()?;
        while let Some(op_tok) = self.match_token(TokenType::AND) {
            let right = self.parse_not()?;
            left = Expr::Binary {
                op: "and".to_string(),
                left: Box::new(left),
                right: Box::new(right),
                line: op_tok.line,
                column: op_tok.column,
            };
        }
        Ok(left)
    }

    // Level 5: Logical NOT `not`
    fn parse_not(&mut self) -> Result<Expr, CompilerDiagnostic> {
        if let Some(op_tok) = self.match_token(TokenType::NOT) {
            let operand = self.parse_not()?;
            return Ok(Expr::Unary {
                op: "not".to_string(),
                operand: Box::new(operand),
                line: op_tok.line,
                column: op_tok.column,
            });
        }
        self.parse_comparison()
    }

    // Level 6: Comparison `== != < <= > >=`
    fn parse_comparison(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let mut left = self.parse_range()?;
        while matches!(
            self.current().kind,
            TokenType::EQ
                | TokenType::NEQ
                | TokenType::LT
                | TokenType::LTE
                | TokenType::GT
                | TokenType::GTE
        ) {
            let op_tok = self.advance();
            let right = self.parse_range()?;
            left = Expr::Binary {
                op: op_tok.value,
                left: Box::new(left),
                right: Box::new(right),
                line: op_tok.line,
                column: op_tok.column,
            };
        }
        Ok(left)
    }

    // Level 7: Range `..` and `..=`
    fn parse_range(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let left = self.parse_bitwise_or()?;
        if matches!(
            self.current().kind,
            TokenType::RANGE | TokenType::RANGE_INCL
        ) {
            let op_tok = self.advance();
            let inclusive = op_tok.kind == TokenType::RANGE_INCL;
            let right = self.parse_bitwise_or()?;
            return Ok(Expr::Range {
                start: Box::new(left),
                end: Box::new(right),
                inclusive,
                line: op_tok.line,
                column: op_tok.column,
            });
        }
        Ok(left)
    }

    // Level 8: Bitwise OR `|`, XOR `^`, AND `&`
    fn parse_bitwise_or(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let mut left = self.parse_bitwise_xor()?;
        while let Some(op_tok) = self.match_token(TokenType::BIT_OR) {
            let right = self.parse_bitwise_xor()?;
            left = Expr::Binary {
                op: "|".to_string(),
                left: Box::new(left),
                right: Box::new(right),
                line: op_tok.line,
                column: op_tok.column,
            };
        }
        Ok(left)
    }

    fn parse_bitwise_xor(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let mut left = self.parse_bitwise_and()?;
        while let Some(op_tok) = self.match_token(TokenType::BIT_XOR) {
            let right = self.parse_bitwise_and()?;
            left = Expr::Binary {
                op: "^".to_string(),
                left: Box::new(left),
                right: Box::new(right),
                line: op_tok.line,
                column: op_tok.column,
            };
        }
        Ok(left)
    }

    fn parse_bitwise_and(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let mut left = self.parse_shift()?;
        while let Some(op_tok) = self.match_token(TokenType::BIT_AND) {
            let right = self.parse_shift()?;
            left = Expr::Binary {
                op: "&".to_string(),
                left: Box::new(left),
                right: Box::new(right),
                line: op_tok.line,
                column: op_tok.column,
            };
        }
        Ok(left)
    }

    // Level 9: Bitwise Shift `<<` and `>>`
    fn parse_shift(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let mut left = self.parse_additive()?;
        while matches!(self.current().kind, TokenType::SHL | TokenType::SHR) {
            let op_tok = self.advance();
            let right = self.parse_additive()?;
            left = Expr::Binary {
                op: op_tok.value,
                left: Box::new(left),
                right: Box::new(right),
                line: op_tok.line,
                column: op_tok.column,
            };
        }
        Ok(left)
    }

    // Level 10: Additive `+ -`
    fn parse_additive(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let mut left = self.parse_multiplicative()?;
        while matches!(self.current().kind, TokenType::PLUS | TokenType::MINUS) {
            let op_tok = self.advance();
            let right = self.parse_multiplicative()?;
            left = Expr::Binary {
                op: op_tok.value,
                left: Box::new(left),
                right: Box::new(right),
                line: op_tok.line,
                column: op_tok.column,
            };
        }
        Ok(left)
    }

    // Level 11: Multiplicative `* / % @`
    fn parse_multiplicative(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let mut left = self.parse_cast()?;
        while matches!(
            self.current().kind,
            TokenType::STAR | TokenType::SLASH | TokenType::PERCENT | TokenType::MATMUL
        ) {
            let op_tok = self.advance();
            let right = self.parse_cast()?;
            left = Expr::Binary {
                op: op_tok.value,
                left: Box::new(left),
                right: Box::new(right),
                line: op_tok.line,
                column: op_tok.column,
            };
        }
        Ok(left)
    }

    // Level 12: Explicit Type Cast `as`
    fn parse_cast(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let mut left = self.parse_unary()?;
        while let Some(as_tok) = self.match_token(TokenType::AS) {
            let target_type = self.parse_type_annotation()?;
            left = Expr::Cast {
                expr: Box::new(left),
                target_type,
                line: as_tok.line,
                column: as_tok.column,
            };
        }
        Ok(left)
    }

    // Level 13: Unary Prefix `- + ~ own borrow share await spawn join atomic recover`
    fn parse_unary(&mut self) -> Result<Expr, CompilerDiagnostic> {
        if matches!(
            self.current().kind,
            TokenType::MINUS | TokenType::PLUS | TokenType::BIT_NOT
        ) {
            let op_tok = self.advance();
            let operand = self.parse_unary()?;
            return Ok(Expr::Unary {
                op: op_tok.value,
                operand: Box::new(operand),
                line: op_tok.line,
                column: op_tok.column,
            });
        }

        if matches!(
            self.current().kind,
            TokenType::OWN | TokenType::BORROW | TokenType::SHARE
        ) {
            let kw_tok = self.advance();
            let mode = if kw_tok.kind == TokenType::BORROW
                && (self.match_token(TokenType::CHANGE).is_some()
                    || self.match_token(TokenType::MUT).is_some())
            {
                "borrow_change".to_string()
            } else {
                kw_tok.value.clone()
            };
            let operand = self.parse_unary()?;
            return Ok(Expr::Ownership {
                mode,
                operand: Box::new(operand),
                line: kw_tok.line,
                column: kw_tok.column,
            });
        }

        if matches!(
            self.current().kind,
            TokenType::AWAIT
                | TokenType::SPAWN
                | TokenType::JOIN
                | TokenType::ATOMIC
                | TokenType::RECOVER
        ) {
            let kw_tok = self.advance();
            let operand = self.parse_unary()?;
            return Ok(Expr::Unary {
                op: kw_tok.value,
                operand: Box::new(operand),
                line: kw_tok.line,
                column: kw_tok.column,
            });
        }

        self.parse_power()
    }

    // Level 14a: Exponentiation `**` (Right-associative)
    fn parse_power(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let base = self.parse_postfix()?;
        if let Some(op_tok) = self.match_token(TokenType::POWER) {
            let exponent = self.parse_unary()?;
            return Ok(Expr::Binary {
                op: "**".to_string(),
                left: Box::new(base),
                right: Box::new(exponent),
                line: op_tok.line,
                column: op_tok.column,
            });
        }
        Ok(base)
    }

    // Level 14b: Postfix `<T>(...)`, `(...)`, `[...]`, `.prop`, `?.prop`, `?`
    fn parse_postfix(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let mut expr = self.parse_primary()?;
        loop {
            // Check for generic call syntax e.g. `Vector<Float32, 3>(0, 0, 0)`
            if self.check(TokenType::LT) {
                let saved = self.pos;
                self.advance(); // consume '<'
                let mut targs = Vec::new();
                let mut ok = false;
                if let Ok(first_ta) = self.parse_type_arg() {
                    targs.push(first_ta);
                    let mut valid_rest = true;
                    while self.match_token(TokenType::COMMA).is_some() {
                        if let Ok(next_ta) = self.parse_type_arg() {
                            targs.push(next_ta);
                        } else {
                            valid_rest = false;
                            break;
                        }
                    }
                    if valid_rest
                        && self.expect_closing_type_gt().is_ok()
                        && self.check(TokenType::LPAREN)
                    {
                        ok = true;
                    }
                }
                if ok {
                    let lp = self.advance(); // consume '('
                    let mut args = Vec::new();
                    if !self.check(TokenType::RPAREN) {
                        args.push(self.parse_call_arg()?);
                        while self.match_token(TokenType::COMMA).is_some() {
                            args.push(self.parse_call_arg()?);
                        }
                    }
                    self.expect(TokenType::RPAREN, "Expected ')' after call arguments")?;
                    expr = Expr::Call {
                        callee: Box::new(expr),
                        type_args: targs,
                        args,
                        line: lp.line,
                        column: lp.column,
                    };
                    continue;
                } else {
                    self.pos = saved;
                }
            }

            if let Some(lp) = self.match_token(TokenType::LPAREN) {
                let mut args = Vec::new();
                if !self.check(TokenType::RPAREN) {
                    args.push(self.parse_call_arg()?);
                    while self.match_token(TokenType::COMMA).is_some() {
                        args.push(self.parse_call_arg()?);
                    }
                }
                self.expect(TokenType::RPAREN, "Expected ')' after call arguments")?;
                expr = Expr::Call {
                    callee: Box::new(expr),
                    type_args: Vec::new(),
                    args,
                    line: lp.line,
                    column: lp.column,
                };
            } else if let Some(dot) = self.match_token(TokenType::DOT) {
                let prop = self.expect_ident_or_keyword_name("Expected property name after '.'")?;
                expr = Expr::Member {
                    object: Box::new(expr),
                    property: prop.value,
                    optional: false,
                    line: dot.line,
                    column: dot.column,
                };
            } else if let Some(odot) = self.match_token(TokenType::OPT_CHAIN) {
                let prop =
                    self.expect_ident_or_keyword_name("Expected property name after '?.'")?;
                expr = Expr::Member {
                    object: Box::new(expr),
                    property: prop.value,
                    optional: true,
                    line: odot.line,
                    column: odot.column,
                };
            } else if let Some(lb) = self.match_token(TokenType::LBRACKET) {
                let idx = self.parse_expression()?;
                self.expect(TokenType::RBRACKET, "Expected ']' after index expression")?;
                expr = Expr::Index {
                    object: Box::new(expr),
                    index: Box::new(idx),
                    line: lb.line,
                    column: lb.column,
                };
            } else if let Some(q_tok) = self.match_token(TokenType::QUESTION) {
                expr = Expr::TryPropagate {
                    expr: Box::new(expr),
                    line: q_tok.line,
                    column: q_tok.column,
                };
            } else {
                break;
            }
        }
        Ok(expr)
    }

    fn parse_call_arg(&mut self) -> Result<CallArg, CompilerDiagnostic> {
        if (self.check(TokenType::IDENT) || self.current().kind.is_contextual_name())
            && self.peek(1).kind == TokenType::ASSIGN
        {
            let name_tok = self.advance();
            self.advance(); // '='
            let val = self.parse_expression()?;
            return Ok(CallArg {
                name: Some(name_tok.value),
                value: val,
            });
        }
        let val = self.parse_expression()?;
        Ok(CallArg {
            name: None,
            value: val,
        })
    }

    fn parse_primary(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let tok = self.current().clone();
        match tok.kind {
            TokenType::INT_LIT => {
                self.advance();
                let v = tok.value.parse::<i64>().unwrap_or(0);
                Ok(Expr::Literal {
                    value: LiteralValue::Int(v),
                    type_name: "Int64".to_string(),
                    line: tok.line,
                    column: tok.column,
                })
            }
            TokenType::FLOAT_LIT => {
                self.advance();
                let v = tok.value.parse::<f64>().unwrap_or(0.0);
                Ok(Expr::Literal {
                    value: LiteralValue::Float(v),
                    type_name: "Float64".to_string(),
                    line: tok.line,
                    column: tok.column,
                })
            }
            TokenType::STRING_LIT => {
                self.advance();
                Ok(Expr::Literal {
                    value: LiteralValue::Str(tok.value),
                    type_name: "Text".to_string(),
                    line: tok.line,
                    column: tok.column,
                })
            }
            TokenType::CHAR_LIT => {
                self.advance();
                let ch = tok.value.chars().next().unwrap_or('\0');
                Ok(Expr::Literal {
                    value: LiteralValue::Char(ch),
                    type_name: "Char".to_string(),
                    line: tok.line,
                    column: tok.column,
                })
            }
            TokenType::BOOL_LIT => {
                self.advance();
                Ok(Expr::Literal {
                    value: LiteralValue::Bool(tok.value == "true"),
                    type_name: "Bool".to_string(),
                    line: tok.line,
                    column: tok.column,
                })
            }
            _ if tok.kind == TokenType::IDENT || tok.kind.is_contextual_name() => {
                self.advance();
                Ok(Expr::Identifier {
                    name: tok.value,
                    line: tok.line,
                    column: tok.column,
                })
            }
            TokenType::LPAREN => {
                let lp = self.advance();
                if self.match_token(TokenType::RPAREN).is_some() {
                    return Ok(Expr::Literal {
                        value: LiteralValue::Str("()".to_string()),
                        type_name: "Unit".to_string(),
                        line: lp.line,
                        column: lp.column,
                    });
                }
                let first = self.parse_expression()?;
                if self.match_token(TokenType::COMMA).is_some() {
                    let mut elems = vec![first];
                    if !self.check(TokenType::RPAREN) {
                        elems.push(self.parse_expression()?);
                        while self.match_token(TokenType::COMMA).is_some() {
                            if self.check(TokenType::RPAREN) {
                                break;
                            }
                            elems.push(self.parse_expression()?);
                        }
                    }
                    self.expect(TokenType::RPAREN, "Expected ')' closing tuple expression")?;
                    return Ok(Expr::List {
                        elements: elems,
                        line: lp.line,
                        column: lp.column,
                    });
                }
                self.expect(
                    TokenType::RPAREN,
                    "Expected ')' after parenthesized expression",
                )?;
                Ok(first)
            }
            TokenType::LBRACKET => {
                let lb = self.advance();
                let mut elements = Vec::new();
                if !self.check(TokenType::RBRACKET) {
                    elements.push(self.parse_expression()?);
                    while self.match_token(TokenType::COMMA).is_some() {
                        if self.check(TokenType::RBRACKET) {
                            break;
                        }
                        elements.push(self.parse_expression()?);
                    }
                }
                self.expect(TokenType::RBRACKET, "Expected ']' closing list literal")?;
                Ok(Expr::List {
                    elements,
                    line: lb.line,
                    column: lb.column,
                })
            }
            _ => Err(self.error_at(
                &tok,
                format!(
                    "Unexpected token {} ('{}') while parsing expression",
                    tok.kind.as_str(),
                    tok.value
                ),
            )),
        }
    }
}
