use crate::ast::{Expr, LiteralValue, Program, Stmt};

pub struct Formatter;

impl Formatter {
    pub fn format_program(program: &Program) -> String {
        let mut lines: Vec<String> = Vec::new();
        if let Some(ref m) = program.module_name {
            lines.push(format!("module {}", m));
            lines.push(String::new());
        }
        for stmt in &program.statements {
            Self::format_stmt(stmt, 0, &mut lines);
        }
        while lines.last().map(|l| l.is_empty()).unwrap_or(false) {
            lines.pop();
        }
        format!("{}\n", lines.join("\n"))
    }

    /// Migrates Generation 0.1/0.2 `.obs` AST to canonical OBSTACLE v1.0 syntax
    /// (`let` -> `store`, `mut` -> `change`, `fn` -> `action`, `if/elif/else` -> `when/otherwise`, `struct` -> `data`, `print` -> `show`).
    pub fn migrate_to_v1(program: &Program) -> String {
        let mut lines: Vec<String> = Vec::new();
        if let Some(ref m) = program.module_name {
            lines.push(format!("module {}", m));
            lines.push(String::new());
        }
        for stmt in &program.statements {
            Self::format_stmt_mode(stmt, 0, &mut lines, true);
        }
        while lines.last().map(|l| l.is_empty()).unwrap_or(false) {
            lines.pop();
        }
        format!("{}\n", lines.join("\n"))
    }

    fn indent_str(level: usize) -> String {
        "    ".repeat(level)
    }

    fn format_stmt(stmt: &Stmt, level: usize, out: &mut Vec<String>) {
        Self::format_stmt_mode(stmt, level, out, false);
    }

    fn format_stmt_mode(stmt: &Stmt, level: usize, out: &mut Vec<String>, migrate_v1: bool) {
        let pad = Self::indent_str(level);
        match stmt {
            Stmt::ImportDecl { module_path, .. } => {
                out.push(format!("{}import {}", pad, module_path));
                out.push(String::new());
            }
            Stmt::VarDecl {
                decl_keyword,
                name,
                mutable,
                is_const,
                type_annotation,
                initializer,
                ..
            } => {
                let kw = if migrate_v1 {
                    if *is_const {
                        "seal"
                    } else if *mutable {
                        "change"
                    } else {
                        "store"
                    }
                } else {
                    decl_keyword.as_str()
                };
                let ta = match type_annotation {
                    Some(t) => format!(": {}", t.display_name()),
                    None => String::new(),
                };
                out.push(format!(
                    "{}{} {}{} = {}",
                    pad,
                    kw,
                    name,
                    ta,
                    Self::format_expr_mode(initializer, migrate_v1)
                ));
            }
            Stmt::AssignStmt {
                is_change_kw,
                target,
                op,
                value,
                ..
            } => {
                let prefix = if *is_change_kw || migrate_v1 {
                    "change "
                } else {
                    ""
                };
                out.push(format!(
                    "{}{}{} {} {}",
                    pad,
                    prefix,
                    Self::format_expr_mode(target, migrate_v1),
                    op,
                    Self::format_expr_mode(value, migrate_v1)
                ));
            }
            Stmt::IfStmt {
                keyword,
                branches,
                else_body,
                ..
            } => {
                let use_when = migrate_v1 || keyword == "when";
                for (i, b) in branches.iter().enumerate() {
                    let kw = if i == 0 {
                        if use_when {
                            "when"
                        } else {
                            "if"
                        }
                    } else if use_when {
                        "otherwise when"
                    } else {
                        "elif"
                    };
                    out.push(format!(
                        "{}{} {}:",
                        pad,
                        kw,
                        Self::format_expr_mode(&b.condition, migrate_v1)
                    ));
                    for s in &b.body {
                        Self::format_stmt_mode(s, level + 1, out, migrate_v1);
                    }
                }
                if let Some(eb) = else_body {
                    let else_kw = if use_when { "otherwise" } else { "else" };
                    out.push(format!("{}{}:", pad, else_kw));
                    for s in eb {
                        Self::format_stmt_mode(s, level + 1, out, migrate_v1);
                    }
                }
            }
            Stmt::MatchStmt { subject, arms, .. } => {
                out.push(format!(
                    "{}match {}:",
                    pad,
                    Self::format_expr_mode(subject, migrate_v1)
                ));
                for arm in arms {
                    let pat_str = match &arm.pattern {
                        Some(p) => Self::format_expr_mode(p, migrate_v1),
                        None => "otherwise".to_string(),
                    };
                    out.push(format!("{}    {}:", pad, pat_str));
                    for s in &arm.body {
                        Self::format_stmt_mode(s, level + 2, out, migrate_v1);
                    }
                }
            }
            Stmt::LoopStmt { body, .. } => {
                out.push(format!("{}loop:", pad));
                for s in body {
                    Self::format_stmt_mode(s, level + 1, out, migrate_v1);
                }
            }
            Stmt::ForStmt {
                iterator_name,
                iterable,
                body,
                ..
            } => {
                out.push(format!(
                    "{}for {} in {}:",
                    pad,
                    iterator_name,
                    Self::format_expr_mode(iterable, migrate_v1)
                ));
                for s in body {
                    Self::format_stmt_mode(s, level + 1, out, migrate_v1);
                }
            }
            Stmt::WhileStmt {
                condition, body, ..
            } => {
                out.push(format!(
                    "{}while {}:",
                    pad,
                    Self::format_expr_mode(condition, migrate_v1)
                ));
                for s in body {
                    Self::format_stmt_mode(s, level + 1, out, migrate_v1);
                }
            }
            Stmt::BreakStmt { .. } => out.push(format!("{}break", pad)),
            Stmt::ContinueStmt { .. } => out.push(format!("{}continue", pad)),
            Stmt::FnDecl {
                decl_keyword,
                is_async,
                name,
                generic_params,
                params,
                return_type,
                body,
                ..
            } => {
                let kw = if migrate_v1 {
                    "action"
                } else {
                    decl_keyword.as_str()
                };
                let async_prefix = if *is_async { "async " } else { "" };
                let gp_str = if generic_params.is_empty() {
                    String::new()
                } else {
                    format!("<{}>", generic_params.join(", "))
                };
                let p_strs: Vec<String> = params
                    .iter()
                    .map(|p| format!("{}: {}", p.name, p.type_annotation.display_name()))
                    .collect();
                let ret_str = match return_type {
                    Some(t) => format!(" -> {}", t.display_name()),
                    None => String::new(),
                };
                out.push(
                    format!(
                        "{}{}{}{}({}){}:",
                        pad,
                        async_prefix,
                        kw,
                        name,
                        p_strs.join(", "),
                        ret_str
                    )
                    .replacen(
                        &format!("{}{}", kw, name),
                        &format!("{} {}{}", kw, name, gp_str),
                        1,
                    ),
                );
                for s in body {
                    Self::format_stmt_mode(s, level + 1, out, migrate_v1);
                }
                if level == 0 {
                    out.push(String::new());
                }
            }
            Stmt::ReturnStmt { value, .. } => match value {
                Some(v) => out.push(format!(
                    "{}return {}",
                    pad,
                    Self::format_expr_mode(v, migrate_v1)
                )),
                None => out.push(format!("{}return", pad)),
            },
            Stmt::AttemptStmt {
                try_body,
                error_ident,
                rescue_body,
                ensure_body,
                ..
            } => {
                out.push(format!("{}attempt:", pad));
                for s in try_body {
                    Self::format_stmt_mode(s, level + 1, out, migrate_v1);
                }
                match error_ident {
                    Some(err) => out.push(format!("{}rescue {}:", pad, err)),
                    None => out.push(format!("{}rescue:", pad)),
                }
                for s in rescue_body {
                    Self::format_stmt_mode(s, level + 1, out, migrate_v1);
                }
                if let Some(eb) = ensure_body {
                    out.push(format!("{}ensure:", pad));
                    for s in eb {
                        Self::format_stmt_mode(s, level + 1, out, migrate_v1);
                    }
                }
            }
            Stmt::RaiseStmt { error_expr, .. } => {
                out.push(format!(
                    "{}raise {}",
                    pad,
                    Self::format_expr_mode(error_expr, migrate_v1)
                ));
            }
            Stmt::ReleaseStmt { target_name, .. } => {
                out.push(format!("{}release {}", pad, target_name));
            }
            Stmt::BlockStmt {
                block_kind, body, ..
            } => {
                out.push(format!("{}{}:", pad, block_kind));
                for s in body {
                    Self::format_stmt_mode(s, level + 1, out, migrate_v1);
                }
            }
            Stmt::TypeDecl {
                decl_kind,
                name,
                fields,
                methods,
                ..
            } => {
                let kw = if migrate_v1 && decl_kind == "struct" {
                    "data"
                } else {
                    decl_kind.as_str()
                };
                out.push(format!("{}{} {}:", pad, kw, name));
                for f in fields {
                    out.push(format!(
                        "{}    {}: {}",
                        pad,
                        f.name,
                        f.type_annotation.display_name()
                    ));
                }
                for m in methods {
                    Self::format_stmt_mode(m, level + 1, out, migrate_v1);
                }
                if level == 0 {
                    out.push(String::new());
                }
            }
            Stmt::EngineDecl {
                decl_kind,
                name,
                properties,
                ..
            } => {
                out.push(format!("{}{} {} {{", pad, decl_kind, name));
                for p in properties {
                    out.push(format!(
                        "{}    {}: {}",
                        pad,
                        p.key,
                        Self::format_expr_mode(&p.value, migrate_v1)
                    ));
                }
                out.push(format!("{}}}", pad));
                if level == 0 {
                    out.push(String::new());
                }
            }
            Stmt::ExprStmt { expression, .. } => {
                out.push(format!(
                    "{}{}",
                    pad,
                    Self::format_expr_mode(expression, migrate_v1)
                ));
            }
        }
    }

    pub fn format_expr(expr: &Expr) -> String {
        Self::format_expr_mode(expr, false)
    }

    fn format_expr_mode(expr: &Expr, migrate_v1: bool) -> String {
        match expr {
            Expr::Literal { value, .. } => match value {
                LiteralValue::Int(i) => i.to_string(),
                LiteralValue::Float(f) => {
                    if f.fract() == 0.0 {
                        format!("{:.1}", f)
                    } else {
                        f.to_string()
                    }
                }
                LiteralValue::Bool(b) => if *b { "true" } else { "false" }.to_string(),
                LiteralValue::Str(s) => format!("\"{}\"", s),
                LiteralValue::Char(c) => format!("'{}'", c),
            },
            Expr::Identifier { name, .. } => name.clone(),
            Expr::Unary { op, operand, .. } => {
                if matches!(
                    op.as_str(),
                    "not" | "await" | "spawn" | "join" | "atomic" | "recover"
                ) {
                    format!("{} {}", op, Self::format_expr_mode(operand, migrate_v1))
                } else {
                    format!("{}{}", op, Self::format_expr_mode(operand, migrate_v1))
                }
            }
            Expr::Ownership { mode, operand, .. } => {
                let kw = if mode == "borrow_change" {
                    "borrow change"
                } else {
                    mode.as_str()
                };
                format!("{} {}", kw, Self::format_expr_mode(operand, migrate_v1))
            }
            Expr::Binary {
                op, left, right, ..
            } => {
                format!(
                    "{} {} {}",
                    Self::format_expr_mode(left, migrate_v1),
                    op,
                    Self::format_expr_mode(right, migrate_v1)
                )
            }
            Expr::Range {
                start,
                end,
                inclusive,
                ..
            } => {
                let op = if *inclusive { "..=" } else { ".." };
                format!(
                    "{}{}{}",
                    Self::format_expr_mode(start, migrate_v1),
                    op,
                    Self::format_expr_mode(end, migrate_v1)
                )
            }
            Expr::Cast {
                expr: inner,
                target_type,
                ..
            } => format!(
                "{} as {}",
                Self::format_expr_mode(inner, migrate_v1),
                target_type.display_name()
            ),
            Expr::TryPropagate { expr: inner, .. } => {
                format!("{}?", Self::format_expr_mode(inner, migrate_v1))
            }
            Expr::List { elements, .. } => {
                let els: Vec<String> = elements
                    .iter()
                    .map(|e| Self::format_expr_mode(e, migrate_v1))
                    .collect();
                format!("[{}]", els.join(", "))
            }
            Expr::Index { object, index, .. } => {
                format!(
                    "{}[{}]",
                    Self::format_expr_mode(object, migrate_v1),
                    Self::format_expr_mode(index, migrate_v1)
                )
            }
            Expr::Member {
                object,
                property,
                optional,
                ..
            } => {
                let sep = if *optional { "?." } else { "." };
                format!(
                    "{}{}{}",
                    Self::format_expr_mode(object, migrate_v1),
                    sep,
                    property
                )
            }
            Expr::Call {
                callee,
                type_args,
                args,
                ..
            } => {
                let mut callee_str = Self::format_expr_mode(callee, migrate_v1);
                if migrate_v1 && callee_str == "print" {
                    callee_str = "show".to_string();
                }
                let targs_str = if type_args.is_empty() {
                    String::new()
                } else {
                    let ts: Vec<String> = type_args.iter().map(|t| t.display_name()).collect();
                    format!("<{}>", ts.join(", "))
                };
                let arg_strs: Vec<String> = args
                    .iter()
                    .map(|a| match &a.name {
                        Some(k) => {
                            format!("{}={}", k, Self::format_expr_mode(&a.value, migrate_v1))
                        }
                        None => Self::format_expr_mode(&a.value, migrate_v1),
                    })
                    .collect();
                format!("{}{}({})", callee_str, targs_str, arg_strs.join(", "))
            }
        }
    }
}
