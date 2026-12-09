use crate::diagnostics::json_escape;

#[derive(Debug, Clone)]
pub struct TypeAnnotation {
    pub name: String,
    pub type_args: Vec<TypeAnnotation>,
    pub line: usize,
    pub column: usize,
}

impl TypeAnnotation {
    pub fn display_name(&self) -> String {
        if self.type_args.is_empty() {
            self.name.clone()
        } else {
            let inner: Vec<String> = self.type_args.iter().map(|t| t.display_name()).collect();
            format!("{}[{}]", self.name, inner.join(", "))
        }
    }

    pub fn to_json(&self) -> String {
        let args_json: Vec<String> = self.type_args.iter().map(|t| t.to_json()).collect();
        format!(
            "{{\"kind\":\"TypeAnnotation\",\"name\":\"{}\",\"type_args\":[{}],\"line\":{},\"column\":{}}}",
            json_escape(&self.name),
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
        format!("{{\"name\":{},\"value\":{}}}", name_field, self.value.to_json())
    }
}

#[derive(Debug, Clone)]
pub enum LiteralValue {
    Int(i64),
    Float(f64),
    Bool(bool),
    Str(String),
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
    Call {
        callee: Box<Expr>,
        args: Vec<CallArg>,
        line: usize,
        column: usize,
    },
    Member {
        object: Box<Expr>,
        property: String,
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
}

impl Expr {
    pub fn line(&self) -> usize {
        match self {
            Expr::Literal { line, .. }
            | Expr::Identifier { line, .. }
            | Expr::Binary { line, .. }
            | Expr::Unary { line, .. }
            | Expr::Call { line, .. }
            | Expr::Member { line, .. }
            | Expr::Index { line, .. }
            | Expr::List { line, .. } => *line,
        }
    }

    pub fn column(&self) -> usize {
        match self {
            Expr::Literal { column, .. }
            | Expr::Identifier { column, .. }
            | Expr::Binary { column, .. }
            | Expr::Unary { column, .. }
            | Expr::Call { column, .. }
            | Expr::Member { column, .. }
            | Expr::Index { column, .. }
            | Expr::List { column, .. } => *column,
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
            Expr::Call {
                callee,
                args,
                line,
                column,
            } => {
                let args_json: Vec<String> = args.iter().map(|a| a.to_json()).collect();
                format!(
                    "{{\"kind\":\"CallExpr\",\"callee\":{},\"args\":[{}],\"line\":{},\"column\":{}}}",
                    callee.to_json(),
                    args_json.join(","),
                    line,
                    column
                )
            }
            Expr::Member {
                object,
                property,
                line,
                column,
            } => format!(
                "{{\"kind\":\"MemberExpr\",\"object\":{},\"property\":\"{}\",\"line\":{},\"column\":{}}}",
                object.to_json(),
                json_escape(property),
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
        name: String,
        mutable: bool,
        type_annotation: Option<TypeAnnotation>,
        initializer: Expr,
        line: usize,
        column: usize,
    },
    AssignStmt {
        target: Expr,
        op: String,
        value: Expr,
        line: usize,
        column: usize,
    },
    IfStmt {
        branches: Vec<IfBranch>,
        else_body: Option<Vec<Stmt>>,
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
    FnDecl {
        name: String,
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
    TypeDecl {
        decl_kind: String,
        name: String,
        fields: Vec<FieldDecl>,
        line: usize,
        column: usize,
    },
    EngineDecl {
        decl_kind: String,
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
                name,
                mutable,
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
                    "{{\"kind\":\"VarDecl\",\"name\":\"{}\",\"mutable\":{},\"type_annotation\":{},\"initializer\":{},\"line\":{},\"column\":{}}}",
                    json_escape(name),
                    if *mutable { "true" } else { "false" },
                    ta,
                    initializer.to_json(),
                    line,
                    column
                )
            }
            Stmt::AssignStmt {
                target,
                op,
                value,
                line,
                column,
            } => format!(
                "{{\"kind\":\"AssignStmt\",\"target\":{},\"op\":\"{}\",\"value\":{},\"line\":{},\"column\":{}}}",
                target.to_json(),
                json_escape(op),
                value.to_json(),
                line,
                column
            ),
            Stmt::IfStmt {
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
                    "{{\"kind\":\"IfStmt\",\"branches\":[{}],\"else_body\":{},\"line\":{},\"column\":{}}}",
                    b_json.join(","),
                    e_json,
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
            Stmt::FnDecl {
                name,
                params,
                return_type,
                body,
                line,
                column,
            } => {
                let p_json: Vec<String> = params.iter().map(|p| p.to_json()).collect();
                let rt_json = match return_type {
                    Some(t) => t.to_json(),
                    None => "null".to_string(),
                };
                let b_json: Vec<String> = body.iter().map(|s| s.to_json()).collect();
                format!(
                    "{{\"kind\":\"FnDecl\",\"name\":\"{}\",\"params\":[{}],\"return_type\":{},\"body\":[{}],\"line\":{},\"column\":{}}}",
                    json_escape(name),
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
            Stmt::TypeDecl {
                decl_kind,
                name,
                fields,
                line,
                column,
            } => {
                let f_json: Vec<String> = fields.iter().map(|f| f.to_json()).collect();
                format!(
                    "{{\"kind\":\"TypeDecl\",\"decl_kind\":\"{}\",\"name\":\"{}\",\"fields\":[{}],\"line\":{},\"column\":{}}}",
                    json_escape(decl_kind),
                    json_escape(name),
                    f_json.join(","),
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
