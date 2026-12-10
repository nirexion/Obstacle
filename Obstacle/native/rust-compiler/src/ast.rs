use crate::diagnostics::json_escape;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TypeAnnotation {
    pub name: String,
    pub type_args: Vec<TypeAnnotation>,
    pub bracket_style: char, // '<' or '['
    pub line: usize,
    pub column: usize,
}

impl TypeAnnotation {
    pub fn simple(name: impl Into<String>, line: usize, column: usize) -> Self {
        Self {
            name: name.into(),
            type_args: Vec::new(),
            bracket_style: '<',
            line,
            column,
        }
    }

    pub fn display_name(&self) -> String {
        if self.name == "__Shape__" {
            let inner: Vec<String> = self.type_args.iter().map(|t| t.display_name()).collect();
            return format!("[{}]", inner.join(", "));
        }
        if self.type_args.is_empty() {
            self.name.clone()
        } else {
            let inner: Vec<String> = self.type_args.iter().map(|t| t.display_name()).collect();
            if self.bracket_style == '[' {
                format!("{}[{}]", self.name, inner.join(", "))
            } else {
                format!("{}<{}>", self.name, inner.join(", "))
            }
        }
    }

    pub fn to_json(&self) -> String {
        let args_json: Vec<String> = self.type_args.iter().map(|t| t.to_json()).collect();
        format!(
            "{{\"kind\":\"TypeAnnotation\",\"name\":\"{}\",\"display\":\"{}\",\"type_args\":[{}],\"line\":{},\"column\":{}}}",
            json_escape(&self.name),
            json_escape(&self.display_name()),
            args_json.join(","),
            self.line,
            self.column
        )
    }
}

#[derive(Debug, Clone)]
pub struct Param {
    pub name: String,
    pub type_annotation: TypeAnnotation,
    pub line: usize,
    pub column: usize,
}

impl Param {
    pub fn to_json(&self) -> String {
        format!(
            "{{\"kind\":\"Param\",\"name\":\"{}\",\"type_annotation\":{},\"line\":{},\"column\":{}}}",
            json_escape(&self.name),
            self.type_annotation.to_json(),
            self.line,
            self.column
        )
    }
}

#[derive(Debug, Clone)]
pub struct FieldDecl {
    pub name: String,
    pub type_annotation: TypeAnnotation,
    pub line: usize,
    pub column: usize,
}

impl FieldDecl {
    pub fn to_json(&self) -> String {
        format!(
            "{{\"kind\":\"FieldDecl\",\"name\":\"{}\",\"type_annotation\":{},\"line\":{},\"column\":{}}}",
            json_escape(&self.name),
            self.type_annotation.to_json(),
            self.line,
            self.column
        )
    }
}

#[derive(Debug, Clone)]
pub struct EngineProp {
    pub key: String,
    pub value: Expr,
    pub line: usize,
    pub column: usize,
}

impl EngineProp {
    pub fn to_json(&self) -> String {
        format!(
            "{{\"kind\":\"EngineProp\",\"key\":\"{}\",\"value\":{},\"line\":{},\"column\":{}}}",
            json_escape(&self.key),
            self.value.to_json(),
            self.line,
            self.column
        )
    }
}

#[derive(Debug, Clone)]
pub struct IfBranch {
    pub condition: Expr,
    pub body: Vec<Stmt>,
    pub line: usize,
    pub column: usize,
}

impl IfBranch {
    pub fn to_json(&self) -> String {
        let body_json: Vec<String> = self.body.iter().map(|s| s.to_json()).collect();
        format!(
            "{{\"kind\":\"IfBranch\",\"condition\":{},\"body\":[{}],\"line\":{},\"column\":{}}}",
            self.condition.to_json(),
            body_json.join(","),
            self.line,
            self.column
        )
    }
}

#[derive(Debug, Clone)]
pub struct MatchArm {
    pub pattern: Option<Expr>, // None => wildcard / otherwise arm
    pub body: Vec<Stmt>,
    pub line: usize,
    pub column: usize,
}

impl MatchArm {
    pub fn to_json(&self) -> String {
        let pat_json = match &self.pattern {
            Some(p) => p.to_json(),
            None => "null".to_string(),
        };
        let body_json: Vec<String> = self.body.iter().map(|s| s.to_json()).collect();
        format!(
            "{{\"kind\":\"MatchArm\",\"pattern\":{},\"body\":[{}],\"line\":{},\"column\":{}}}",
            pat_json,
            body_json.join(","),
            self.line,
            self.column
        )
    }
}

#[derive(Debug, Clone)]
pub struct CallArg {
    pub name: Option<String>,
    pub value: Expr,
}

impl CallArg {
    pub fn to_json(&self) -> String {
        let name_field = match &self.name {
            Some(n) => format!("\"{}\"", json_escape(n)),
            None => "null".to_string(),
        };
        format!(
            "{{\"name\":{},\"value\":{}}}",
            name_field,
            self.value.to_json()
        )
    }
}

#[derive(Debug, Clone)]
pub enum LiteralValue {
    Int(i64),
    Float(f64),
    Bool(bool),
    Str(String),
    Char(char),
}

#[derive(Debug, Clone)]
pub enum Expr {
    Literal {
        value: LiteralValue,
        type_name: String,
        line: usize,
        column: usize,
    },
    Identifier {
        name: String,
        line: usize,
        column: usize,
    },
    Binary {
        op: String,
        left: Box<Expr>,
        right: Box<Expr>,
        line: usize,
        column: usize,
    },
    Unary {
        op: String,
        operand: Box<Expr>,
        line: usize,
        column: usize,
    },
    Ownership {
        mode: String, // "own", "borrow", "borrow_change", "share"
        operand: Box<Expr>,
        line: usize,
        column: usize,
    },
    Call {
        callee: Box<Expr>,
        type_args: Vec<TypeAnnotation>,
        args: Vec<CallArg>,
        line: usize,
        column: usize,
    },
    Member {
        object: Box<Expr>,
        property: String,
        optional: bool,
        line: usize,
        column: usize,
    },
    Index {
        object: Box<Expr>,
        index: Box<Expr>,
        line: usize,
        column: usize,
    },
    List {
        elements: Vec<Expr>,
        line: usize,
        column: usize,
    },
    Range {
        start: Box<Expr>,
        end: Box<Expr>,
        inclusive: bool,
        line: usize,
        column: usize,
    },
    Cast {
        expr: Box<Expr>,
        target_type: TypeAnnotation,
        line: usize,
        column: usize,
    },
    TryPropagate {
        expr: Box<Expr>,
        line: usize,
        column: usize,
    },
}

impl Expr {
    pub fn line(&self) -> usize {
        match self {
            Expr::Literal { line, .. }
            | Expr::Identifier { line, .. }
            | Expr::Binary { line, .. }
            | Expr::Unary { line, .. }
            | Expr::Ownership { line, .. }
            | Expr::Call { line, .. }
            | Expr::Member { line, .. }
            | Expr::Index { line, .. }
            | Expr::List { line, .. }
            | Expr::Range { line, .. }
            | Expr::Cast { line, .. }
            | Expr::TryPropagate { line, .. } => *line,
        }
    }

    pub fn column(&self) -> usize {
        match self {
            Expr::Literal { column, .. }
            | Expr::Identifier { column, .. }
            | Expr::Binary { column, .. }
            | Expr::Unary { column, .. }
            | Expr::Ownership { column, .. }
            | Expr::Call { column, .. }
            | Expr::Member { column, .. }
            | Expr::Index { column, .. }
            | Expr::List { column, .. }
            | Expr::Range { column, .. }
            | Expr::Cast { column, .. }
            | Expr::TryPropagate { column, .. } => *column,
        }
    }

    pub fn to_json(&self) -> String {
        match self {
            Expr::Literal {
                value,
                type_name,
                line,
                column,
            } => {
                let val_json = match value {
                    LiteralValue::Int(i) => i.to_string(),
                    LiteralValue::Float(f) => format!("{}", f),
                    LiteralValue::Bool(b) => if *b { "true" } else { "false" }.to_string(),
                    LiteralValue::Str(s) => format!("\"{}\"", json_escape(s)),
                    LiteralValue::Char(c) => format!("\"{}\"", json_escape(&c.to_string())),
                };
                format!(
                    "{{\"kind\":\"LiteralExpr\",\"value\":{},\"type_name\":\"{}\",\"line\":{},\"column\":{}}}",
                    val_json,
                    json_escape(type_name),
                    line,
                    column
                )
            }
            Expr::Identifier { name, line, column } => format!(
                "{{\"kind\":\"IdentifierExpr\",\"name\":\"{}\",\"line\":{},\"column\":{}}}",
                json_escape(name),
                line,
                column
            ),
            Expr::Binary {
                op,
                left,
                right,
                line,
                column,
            } => format!(
                "{{\"kind\":\"BinaryExpr\",\"op\":\"{}\",\"left\":{},\"right\":{},\"line\":{},\"column\":{}}}",
                json_escape(op),
                left.to_json(),
                right.to_json(),
                line,
                column
            ),
            Expr::Unary {
                op,
                operand,
                line,
                column,
            } => format!(
                "{{\"kind\":\"UnaryExpr\",\"op\":\"{}\",\"operand\":{},\"line\":{},\"column\":{}}}",
                json_escape(op),
                operand.to_json(),
                line,
                column
            ),
            Expr::Ownership {
                mode,
                operand,
                line,
                column,
            } => format!(
                "{{\"kind\":\"OwnershipExpr\",\"mode\":\"{}\",\"operand\":{},\"line\":{},\"column\":{}}}",
                json_escape(mode),
                operand.to_json(),
                line,
                column
            ),
            Expr::Call {
                callee,
                type_args,
                args,
                line,
                column,
            } => {
                let targs_json: Vec<String> = type_args.iter().map(|t| t.to_json()).collect();
                let args_json: Vec<String> = args.iter().map(|a| a.to_json()).collect();
                format!(
                    "{{\"kind\":\"CallExpr\",\"callee\":{},\"type_args\":[{}],\"args\":[{}],\"line\":{},\"column\":{}}}",
                    callee.to_json(),
                    targs_json.join(","),
                    args_json.join(","),
                    line,
                    column
                )
            }
            Expr::Member {
                object,
                property,
                optional,
                line,
                column,
            } => format!(
                "{{\"kind\":\"MemberExpr\",\"object\":{},\"property\":\"{}\",\"optional\":{},\"line\":{},\"column\":{}}}",
                object.to_json(),
                json_escape(property),
                if *optional { "true" } else { "false" },
                line,
                column
            ),
            Expr::Index {
                object,
                index,
                line,
                column,
            } => format!(
                "{{\"kind\":\"IndexExpr\",\"object\":{},\"index\":{},\"line\":{},\"column\":{}}}",
                object.to_json(),
                index.to_json(),
                line,
                column
            ),
            Expr::List {
                elements,
                line,
                column,
            } => {
                let el_json: Vec<String> = elements.iter().map(|e| e.to_json()).collect();
                format!(
                    "{{\"kind\":\"ListExpr\",\"elements\":[{}],\"line\":{},\"column\":{}}}",
                    el_json.join(","),
                    line,
                    column
                )
            }
            Expr::Range {
                start,
                end,
                inclusive,
                line,
                column,
            } => format!(
                "{{\"kind\":\"RangeExpr\",\"start\":{},\"end\":{},\"inclusive\":{},\"line\":{},\"column\":{}}}",
                start.to_json(),
                end.to_json(),
                if *inclusive { "true" } else { "false" },
                line,
                column
            ),
            Expr::Cast {
                expr,
                target_type,
                line,
                column,
            } => format!(
                "{{\"kind\":\"CastExpr\",\"expr\":{},\"target_type\":{},\"line\":{},\"column\":{}}}",
                expr.to_json(),
                target_type.to_json(),
                line,
                column
            ),
            Expr::TryPropagate { expr, line, column } => format!(
                "{{\"kind\":\"TryPropagateExpr\",\"expr\":{},\"line\":{},\"column\":{}}}",
                expr.to_json(),
                line,
                column
            ),
        }
    }
}

#[derive(Debug, Clone)]
pub enum Stmt {
    ImportDecl {
        module_path: String,
        line: usize,
        column: usize,
    },
    VarDecl {
        decl_keyword: String, // "store", "change", "seal", "let", "mut"
        name: String,
        mutable: bool,
        is_const: bool,
        type_annotation: Option<TypeAnnotation>,
        initializer: Expr,
        line: usize,
        column: usize,
    },
    AssignStmt {
        is_change_kw: bool,
        target: Expr,
        op: String,
        value: Expr,
        line: usize,
        column: usize,
    },
    IfStmt {
        keyword: String, // "when" or "if"
        branches: Vec<IfBranch>,
        else_body: Option<Vec<Stmt>>,
        line: usize,
        column: usize,
    },
    MatchStmt {
        subject: Expr,
        arms: Vec<MatchArm>,
        line: usize,
        column: usize,
    },
    LoopStmt {
        body: Vec<Stmt>,
        line: usize,
        column: usize,
    },
    ForStmt {
        iterator_name: String,
        iterable: Expr,
        body: Vec<Stmt>,
        line: usize,
        column: usize,
    },
    WhileStmt {
        condition: Expr,
        body: Vec<Stmt>,
        line: usize,
        column: usize,
    },
    BreakStmt {
        line: usize,
        column: usize,
    },
    ContinueStmt {
        line: usize,
        column: usize,
    },
    FnDecl {
        decl_keyword: String, // "action" or "fn"
        visibility: String,   // "public", "export", "private"
        is_async: bool,
        is_inline: bool,
        is_native: bool,
        name: String,
        generic_params: Vec<String>,
        params: Vec<Param>,
        return_type: Option<TypeAnnotation>,
        body: Vec<Stmt>,
        line: usize,
        column: usize,
    },
    ReturnStmt {
        value: Option<Expr>,
        line: usize,
        column: usize,
    },
    AttemptStmt {
        try_body: Vec<Stmt>,
        error_ident: Option<String>,
        rescue_body: Vec<Stmt>,
        ensure_body: Option<Vec<Stmt>>,
        line: usize,
        column: usize,
    },
    RaiseStmt {
        error_expr: Expr,
        line: usize,
        column: usize,
    },
    ReleaseStmt {
        target_name: String,
        line: usize,
        column: usize,
    },
    BlockStmt {
        block_kind: String, // "parallel", "unsafe"
        body: Vec<Stmt>,
        line: usize,
        column: usize,
    },
    TypeDecl {
        decl_kind: String, // "data", "type", "struct", "interface", "implement"
        name: String,
        target_type: Option<String>,
        generic_params: Vec<String>,
        fields: Vec<FieldDecl>,
        methods: Vec<Stmt>,
        line: usize,
        column: usize,
    },
    EngineDecl {
        decl_kind: String, // "agent", "network", "model", "world", "entity", "scene", "system", "npc"
        name: String,
        properties: Vec<EngineProp>,
        line: usize,
        column: usize,
    },
    ExprStmt {
        expression: Expr,
        line: usize,
        column: usize,
    },
}

impl Stmt {
    pub fn to_json(&self) -> String {
        match self {
            Stmt::ImportDecl {
                module_path,
                line,
                column,
            } => format!(
                "{{\"kind\":\"ImportDecl\",\"module_path\":\"{}\",\"line\":{},\"column\":{}}}",
                json_escape(module_path),
                line,
                column
            ),
            Stmt::VarDecl {
                decl_keyword,
                name,
                mutable,
                is_const,
                type_annotation,
                initializer,
                line,
                column,
            } => {
                let ta = match type_annotation {
                    Some(t) => t.to_json(),
                    None => "null".to_string(),
                };
                format!(
                    "{{\"kind\":\"VarDecl\",\"decl_keyword\":\"{}\",\"name\":\"{}\",\"mutable\":{},\"is_const\":{},\"type_annotation\":{},\"initializer\":{},\"line\":{},\"column\":{}}}",
                    json_escape(decl_keyword),
                    json_escape(name),
                    if *mutable { "true" } else { "false" },
                    if *is_const { "true" } else { "false" },
                    ta,
                    initializer.to_json(),
                    line,
                    column
                )
            }
            Stmt::AssignStmt {
                is_change_kw,
                target,
                op,
                value,
                line,
                column,
            } => format!(
                "{{\"kind\":\"AssignStmt\",\"is_change_kw\":{},\"target\":{},\"op\":\"{}\",\"value\":{},\"line\":{},\"column\":{}}}",
                if *is_change_kw { "true" } else { "false" },
                target.to_json(),
                json_escape(op),
                value.to_json(),
                line,
                column
            ),
            Stmt::IfStmt {
                keyword,
                branches,
                else_body,
                line,
                column,
            } => {
                let b_json: Vec<String> = branches.iter().map(|b| b.to_json()).collect();
                let e_json = match else_body {
                    Some(stmts) => {
                        let s: Vec<String> = stmts.iter().map(|st| st.to_json()).collect();
                        format!("[{}]", s.join(","))
                    }
                    None => "null".to_string(),
                };
                format!(
                    "{{\"kind\":\"IfStmt\",\"keyword\":\"{}\",\"branches\":[{}],\"else_body\":{},\"line\":{},\"column\":{}}}",
                    json_escape(keyword),
                    b_json.join(","),
                    e_json,
                    line,
                    column
                )
            }
            Stmt::MatchStmt {
                subject,
                arms,
                line,
                column,
            } => {
                let a_json: Vec<String> = arms.iter().map(|a| a.to_json()).collect();
                format!(
                    "{{\"kind\":\"MatchStmt\",\"subject\":{},\"arms\":[{}],\"line\":{},\"column\":{}}}",
                    subject.to_json(),
                    a_json.join(","),
                    line,
                    column
                )
            }
            Stmt::LoopStmt { body, line, column } => {
                let b_json: Vec<String> = body.iter().map(|s| s.to_json()).collect();
                format!(
                    "{{\"kind\":\"LoopStmt\",\"body\":[{}],\"line\":{},\"column\":{}}}",
                    b_json.join(","),
                    line,
                    column
                )
            }
            Stmt::ForStmt {
                iterator_name,
                iterable,
                body,
                line,
                column,
            } => {
                let b_json: Vec<String> = body.iter().map(|s| s.to_json()).collect();
                format!(
                    "{{\"kind\":\"ForStmt\",\"iterator_name\":\"{}\",\"iterable\":{},\"body\":[{}],\"line\":{},\"column\":{}}}",
                    json_escape(iterator_name),
                    iterable.to_json(),
                    b_json.join(","),
                    line,
                    column
                )
            }
            Stmt::WhileStmt {
                condition,
                body,
                line,
                column,
            } => {
                let b_json: Vec<String> = body.iter().map(|s| s.to_json()).collect();
                format!(
                    "{{\"kind\":\"WhileStmt\",\"condition\":{},\"body\":[{}],\"line\":{},\"column\":{}}}",
                    condition.to_json(),
                    b_json.join(","),
                    line,
                    column
                )
            }
            Stmt::BreakStmt { line, column } => format!(
                "{{\"kind\":\"BreakStmt\",\"line\":{},\"column\":{}}}",
                line, column
            ),
            Stmt::ContinueStmt { line, column } => format!(
                "{{\"kind\":\"ContinueStmt\",\"line\":{},\"column\":{}}}",
                line, column
            ),
            Stmt::FnDecl {
                decl_keyword,
                visibility,
                is_async,
                name,
                generic_params,
                params,
                return_type,
                body,
                line,
                column,
                ..
            } => {
                let gp_json: Vec<String> = generic_params
                    .iter()
                    .map(|g| format!("\"{}\"", json_escape(g)))
                    .collect();
                let p_json: Vec<String> = params.iter().map(|p| p.to_json()).collect();
                let rt_json = match return_type {
                    Some(t) => t.to_json(),
                    None => "null".to_string(),
                };
                let b_json: Vec<String> = body.iter().map(|s| s.to_json()).collect();
                format!(
                    "{{\"kind\":\"FnDecl\",\"decl_keyword\":\"{}\",\"visibility\":\"{}\",\"is_async\":{},\"name\":\"{}\",\"generic_params\":[{}],\"params\":[{}],\"return_type\":{},\"body\":[{}],\"line\":{},\"column\":{}}}",
                    json_escape(decl_keyword),
                    json_escape(visibility),
                    if *is_async { "true" } else { "false" },
                    json_escape(name),
                    gp_json.join(","),
                    p_json.join(","),
                    rt_json,
                    b_json.join(","),
                    line,
                    column
                )
            }
            Stmt::ReturnStmt {
                value,
                line,
                column,
            } => {
                let v_json = match value {
                    Some(v) => v.to_json(),
                    None => "null".to_string(),
                };
                format!(
                    "{{\"kind\":\"ReturnStmt\",\"value\":{},\"line\":{},\"column\":{}}}",
                    v_json, line, column
                )
            }
            Stmt::AttemptStmt {
                try_body,
                error_ident,
                rescue_body,
                ensure_body,
                line,
                column,
            } => {
                let tb: Vec<String> = try_body.iter().map(|s| s.to_json()).collect();
                let rb: Vec<String> = rescue_body.iter().map(|s| s.to_json()).collect();
                let eb = match ensure_body {
                    Some(stmts) => {
                        let s: Vec<String> = stmts.iter().map(|st| st.to_json()).collect();
                        format!("[{}]", s.join(","))
                    }
                    None => "null".to_string(),
                };
                let err_id = match error_ident {
                    Some(id) => format!("\"{}\"", json_escape(id)),
                    None => "null".to_string(),
                };
                format!(
                    "{{\"kind\":\"AttemptStmt\",\"try_body\":[{}],\"error_ident\":{},\"rescue_body\":[{}],\"ensure_body\":{},\"line\":{},\"column\":{}}}",
                    tb.join(","),
                    err_id,
                    rb.join(","),
                    eb,
                    line,
                    column
                )
            }
            Stmt::RaiseStmt {
                error_expr,
                line,
                column,
            } => format!(
                "{{\"kind\":\"RaiseStmt\",\"error_expr\":{},\"line\":{},\"column\":{}}}",
                error_expr.to_json(),
                line,
                column
            ),
            Stmt::ReleaseStmt {
                target_name,
                line,
                column,
            } => format!(
                "{{\"kind\":\"ReleaseStmt\",\"target_name\":\"{}\",\"line\":{},\"column\":{}}}",
                json_escape(target_name),
                line,
                column
            ),
            Stmt::BlockStmt {
                block_kind,
                body,
                line,
                column,
            } => {
                let b_json: Vec<String> = body.iter().map(|s| s.to_json()).collect();
                format!(
                    "{{\"kind\":\"BlockStmt\",\"block_kind\":\"{}\",\"body\":[{}],\"line\":{},\"column\":{}}}",
                    json_escape(block_kind),
                    b_json.join(","),
                    line,
                    column
                )
            }
            Stmt::TypeDecl {
                decl_kind,
                name,
                target_type,
                generic_params,
                fields,
                methods,
                line,
                column,
            } => {
                let gp_json: Vec<String> = generic_params
                    .iter()
                    .map(|g| format!("\"{}\"", json_escape(g)))
                    .collect();
                let f_json: Vec<String> = fields.iter().map(|f| f.to_json()).collect();
                let m_json: Vec<String> = methods.iter().map(|m| m.to_json()).collect();
                let tt_json = match target_type {
                    Some(t) => format!("\"{}\"", json_escape(t)),
                    None => "null".to_string(),
                };
                format!(
                    "{{\"kind\":\"TypeDecl\",\"decl_kind\":\"{}\",\"name\":\"{}\",\"target_type\":{},\"generic_params\":[{}],\"fields\":[{}],\"methods\":[{}],\"line\":{},\"column\":{}}}",
                    json_escape(decl_kind),
                    json_escape(name),
                    tt_json,
                    gp_json.join(","),
                    f_json.join(","),
                    m_json.join(","),
                    line,
                    column
                )
            }
            Stmt::EngineDecl {
                decl_kind,
                name,
                properties,
                line,
                column,
            } => {
                let p_json: Vec<String> = properties.iter().map(|p| p.to_json()).collect();
                format!(
                    "{{\"kind\":\"EngineDecl\",\"decl_kind\":\"{}\",\"name\":\"{}\",\"properties\":[{}],\"line\":{},\"column\":{}}}",
                    json_escape(decl_kind),
                    json_escape(name),
                    p_json.join(","),
                    line,
                    column
                )
            }
            Stmt::ExprStmt {
                expression,
                line,
                column,
            } => format!(
                "{{\"kind\":\"ExprStmt\",\"expression\":{},\"line\":{},\"column\":{}}}",
                expression.to_json(),
                line,
                column
            ),
        }
    }
}

#[derive(Debug, Clone)]
pub struct Program {
    pub module_name: Option<String>,
    pub statements: Vec<Stmt>,
    pub line: usize,
    pub column: usize,
}

impl Program {
    pub fn to_json(&self) -> String {
        let mod_json = match &self.module_name {
            Some(m) => format!("\"{}\"", json_escape(m)),
            None => "null".to_string(),
        };
        let stmts_json: Vec<String> = self.statements.iter().map(|s| s.to_json()).collect();
        format!(
            "{{\"kind\":\"Program\",\"module_name\":{},\"statements\":[{}],\"line\":{},\"column\":{}}}",
            mod_json,
            stmts_json.join(","),
            self.line,
            self.column
        )
    }
}
