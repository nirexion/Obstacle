use crate::ast::{
    CallArg, EngineProp, Expr, FieldDecl, IfBranch, LiteralValue, Param, Program, Stmt,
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
        match cur.kind {
            TokenType::IDENT
            | TokenType::WORLD
            | TokenType::AGENT
            | TokenType::NPC
            | TokenType::MODEL => {
                self.advance();
                Ok(cur)
            }
            _ => Err(self.error_at(
                &cur,
                format!("{} (found {} '{}')", msg, cur.kind.as_str(), cur.value),
            )),
        }
    }

    pub fn parse(&mut self) -> Result<Program, CompilerDiagnostic> {
        self.skip_newlines();
        let mut module_name: Option<String> = None;

        if self.match_token(TokenType::MODULE).is_some() {
            let name_tok = self.expect(TokenType::IDENT, "Expected module name after 'module'")?;
            module_name = Some(name_tok.value);
            self.expect(TokenType::NEWLINE, "Expected newline after module declaration")?;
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
            TokenType::LET | TokenType::MUT => self.parse_var_decl(),
            TokenType::IF => self.parse_if_stmt(),
            TokenType::FOR => self.parse_for_stmt(),
            TokenType::WHILE => self.parse_while_stmt(),
            TokenType::FN => self.parse_fn_decl(),
            TokenType::RETURN => self.parse_return_stmt(),
            TokenType::TYPE | TokenType::STRUCT | TokenType::MODEL => self.parse_type_decl(),
            TokenType::WORLD | TokenType::AGENT | TokenType::NPC => self.parse_engine_decl(),
            _ => self.parse_assign_or_expr_stmt(),
        }
    }

    fn parse_import_decl(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let kw = self.advance();
        let first = self.expect_ident_or_keyword_name("Expected module name after 'import'")?;
        let mut parts = vec![first.value];
        while self.match_token(TokenType::DOT).is_some() {
            let part = self.expect_ident_or_keyword_name("Expected identifier after '.' in import path")?;
            parts.push(part.value);
        }
        if !self.check(TokenType::EOF) && !self.check(TokenType::DEDENT) {
            self.expect(TokenType::NEWLINE, "Expected newline after import declaration")?;
        }
        Ok(Stmt::ImportDecl {
            module_path: parts.join("."),
            line: kw.line,
            column: kw.column,
        })
    }

    fn parse_var_decl(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let kw = self.advance();
        let mutable = kw.kind == TokenType::MUT;
        let name_tok = self.expect_ident_or_keyword_name("Expected variable identifier")?;

        let mut type_ann = None;
        if self.match_token(TokenType::COLON).is_some() {
            type_ann = Some(self.parse_type_annotation()?);
        }

        self.expect(TokenType::ASSIGN, "Expected '=' in variable declaration")?;
        let init = self.parse_expression()?;
        if !self.check(TokenType::EOF) && !self.check(TokenType::DEDENT) {
            self.expect(TokenType::NEWLINE, "Expected newline after variable declaration")?;
        }

        Ok(Stmt::VarDecl {
            name: name_tok.value,
            mutable,
            type_annotation: type_ann,
            initializer: init,
            line: kw.line,
            column: kw.column,
        })
    }

    fn parse_type_annotation(&mut self) -> Result<TypeAnnotation, CompilerDiagnostic> {
        let base_tok = self.expect_ident_or_keyword_name("Expected type name")?;
        let mut type_args = Vec::new();
        if self.match_token(TokenType::LBRACKET).is_some() {
            type_args.push(self.parse_type_annotation()?);
            while self.match_token(TokenType::COMMA).is_some() {
                type_args.push(self.parse_type_annotation()?);
            }
            self.expect(TokenType::RBRACKET, "Expected ']' closing generic type parameter")?;
        }
        Ok(TypeAnnotation {
            name: base_tok.value,
            type_args,
            line: base_tok.line,
            column: base_tok.column,
        })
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
            if !self.check(TokenType::EOF) && !self.check(TokenType::DEDENT) {
                self.expect(TokenType::NEWLINE, "Expected newline after assignment")?;
            }
            let line = expr.line();
            let col = expr.column();
            return Ok(Stmt::AssignStmt {
                target: expr,
                op: op_tok.value,
                value: rhs,
                line,
                column: col,
            });
        }

        if !self.check(TokenType::EOF) && !self.check(TokenType::DEDENT) {
            self.expect(TokenType::NEWLINE, "Expected newline after statement")?;
        }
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

    fn parse_if_stmt(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let if_tok = self.advance();
        let cond = self.parse_expression()?;
        let body = self.parse_block()?;
        let mut branches = vec![IfBranch {
            condition: cond,
            body,
            line: if_tok.line,
            column: if_tok.column,
        }];
        self.skip_newlines();

        while self.check(TokenType::ELIF) {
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
        }

        let mut else_body = None;
        if self.match_token(TokenType::ELSE).is_some() {
            else_body = Some(self.parse_block()?);
        }

        Ok(Stmt::IfStmt {
            branches,
            else_body,
            line: if_tok.line,
            column: if_tok.column,
        })
    }

    fn parse_for_stmt(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let for_tok = self.advance();
        let iter_tok = self.expect_ident_or_keyword_name("Expected loop variable name after 'for'")?;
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

    fn parse_fn_decl(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let fn_tok = self.advance();
        let name_tok = self.expect_ident_or_keyword_name("Expected function name after 'fn'")?;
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

        let body = self.parse_block()?;
        Ok(Stmt::FnDecl {
            name: name_tok.value,
            params,
            return_type,
            body,
            line: fn_tok.line,
            column: fn_tok.column,
        })
    }

    fn parse_param(&mut self) -> Result<Param, CompilerDiagnostic> {
        let p_tok = self.expect_ident_or_keyword_name("Expected parameter name")?;
        self.expect(TokenType::COLON, "Expected ':' after parameter name")?;
        let t_ann = self.parse_type_annotation()?;
        Ok(Param {
            name: p_tok.value,
            type_annotation: t_ann,
            line: p_tok.line,
            column: p_tok.column,
        })
    }

    fn parse_return_stmt(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let ret_tok = self.advance();
        if self.check(TokenType::NEWLINE) || self.check(TokenType::DEDENT) || self.check(TokenType::EOF) {
            self.match_token(TokenType::NEWLINE);
            return Ok(Stmt::ReturnStmt {
                value: None,
                line: ret_tok.line,
                column: ret_tok.column,
            });
        }
        let val = self.parse_expression()?;
        if !self.check(TokenType::EOF) && !self.check(TokenType::DEDENT) {
            self.expect(TokenType::NEWLINE, "Expected newline after return statement")?;
        }
        Ok(Stmt::ReturnStmt {
            value: Some(val),
            line: ret_tok.line,
            column: ret_tok.column,
        })
    }

    fn parse_type_decl(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let kw = self.advance();
        let name_tok = self.expect_ident_or_keyword_name("Expected type identifier")?;
        self.expect(TokenType::COLON, "Expected ':' after type name")?;
        self.expect(TokenType::NEWLINE, "Expected newline after ':'")?;
        self.skip_newlines();
        self.expect(TokenType::INDENT, "Expected indented fields inside type declaration")?;
        self.skip_newlines();

        let mut fields = Vec::new();
        while !self.check(TokenType::DEDENT) && !self.check(TokenType::EOF) {
            let f_tok = self.expect_ident_or_keyword_name("Expected field name")?;
            self.expect(TokenType::COLON, "Expected ':' after field name")?;
            let f_type = self.parse_type_annotation()?;
            if !self.check(TokenType::DEDENT) && !self.check(TokenType::EOF) {
                self.expect(TokenType::NEWLINE, "Expected newline after field declaration")?;
            }
            self.skip_newlines();
            fields.push(FieldDecl {
                name: f_tok.value,
                type_annotation: f_type,
                line: f_tok.line,
                column: f_tok.column,
            });
        }
        self.expect(TokenType::DEDENT, "Expected dedent after type fields")?;

        Ok(Stmt::TypeDecl {
            decl_kind: kw.value,
            name: name_tok.value,
            fields,
            line: kw.line,
            column: kw.column,
        })
    }

    fn parse_engine_decl(&mut self) -> Result<Stmt, CompilerDiagnostic> {
        let kw = self.advance();
        let name_tok = self.expect_ident_or_keyword_name("Expected identifier after world/agent/npc")?;
        let mut properties = Vec::new();

        if self.match_token(TokenType::LBRACE).is_some() {
            while !self.check(TokenType::RBRACE) && !self.check(TokenType::EOF) {
                self.skip_newlines();
                if self.check(TokenType::RBRACE) {
                    break;
                }
                let key_tok = self.expect_ident_or_keyword_name("Expected property key inside declaration")?;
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
            self.expect(TokenType::COLON, "Expected '{' or ':' after declaration name")?;
            self.expect(TokenType::NEWLINE, "Expected newline after ':'")?;
            self.skip_newlines();
            self.expect(TokenType::INDENT, "Expected indented properties inside declaration")?;
            self.skip_newlines();
            while !self.check(TokenType::DEDENT) && !self.check(TokenType::EOF) {
                let key_tok = self.expect_ident_or_keyword_name("Expected property key")?;
                self.expect(TokenType::COLON, "Expected ':' after property key")?;
                let val_expr = self.parse_expression()?;
                if !self.check(TokenType::DEDENT) && !self.check(TokenType::EOF) {
                    self.expect(TokenType::NEWLINE, "Expected newline after property")?;
                }
                self.skip_newlines();
                properties.push(EngineProp {
                    key: key_tok.value,
                    value: val_expr,
                    line: key_tok.line,
                    column: key_tok.column,
                });
            }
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

    // Expressions
    fn parse_expression(&mut self) -> Result<Expr, CompilerDiagnostic> {
        self.parse_or()
    }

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

    fn parse_comparison(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let mut left = self.parse_additive()?;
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

    fn parse_multiplicative(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let mut left = self.parse_unary()?;
        while matches!(
            self.current().kind,
            TokenType::STAR | TokenType::SLASH | TokenType::PERCENT | TokenType::MATMUL
        ) {
            let op_tok = self.advance();
            let right = self.parse_unary()?;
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

    fn parse_unary(&mut self) -> Result<Expr, CompilerDiagnostic> {
        if matches!(self.current().kind, TokenType::MINUS | TokenType::PLUS) {
            let op_tok = self.advance();
            let operand = self.parse_unary()?;
            return Ok(Expr::Unary {
                op: op_tok.value,
                operand: Box::new(operand),
                line: op_tok.line,
                column: op_tok.column,
            });
        }
        self.parse_power()
    }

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

    fn parse_postfix(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let mut expr = self.parse_primary()?;
        loop {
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
                    args,
                    line: lp.line,
                    column: lp.column,
                };
            } else if let Some(dot) = self.match_token(TokenType::DOT) {
                let prop = self.expect_ident_or_keyword_name("Expected property name after '.'")?;
                expr = Expr::Member {
                    object: Box::new(expr),
                    property: prop.value,
                    line: dot.line,
                    column: dot.column,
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
            } else {
                break;
            }
        }
        Ok(expr)
    }

    fn parse_call_arg(&mut self) -> Result<CallArg, CompilerDiagnostic> {
        if self.check(TokenType::IDENT)
            && self.pos + 1 < self.tokens.len()
            && self.tokens[self.pos + 1].kind == TokenType::ASSIGN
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
        Ok(CallArg { name: None, value: val })
    }

    fn parse_primary(&mut self) -> Result<Expr, CompilerDiagnostic> {
        let tok = self.current().clone();
        match tok.kind {
            TokenType::INT_LIT => {
                self.advance();
                let v = tok.value.parse::<i64>().unwrap_or(0);
                Ok(Expr::Literal {
                    value: LiteralValue::Int(v),
                    type_name: "Int".to_string(),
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
                    type_name: "String".to_string(),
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
            TokenType::IDENT
            | TokenType::WORLD
            | TokenType::AGENT
            | TokenType::NPC
            | TokenType::MODEL => {
                self.advance();
                Ok(Expr::Identifier {
                    name: tok.value,
                    line: tok.line,
                    column: tok.column,
                })
            }
            TokenType::LPAREN => {
                self.advance();
                let inner = self.parse_expression()?;
                self.expect(TokenType::RPAREN, "Expected ')' after parenthesized expression")?;
                Ok(inner)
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
