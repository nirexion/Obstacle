use crate::ast::{Expr, LiteralValue, Program, Stmt};

pub struct Formatter;

impl Formatter {
    pub fn format_program(program: &Program) -> String {
        let mut lines: Vec<String> = Vec::new();
        if let Some(ref m) = program.module_name {
            lines.push(format!("module {}", m));
            lines.push(String::new());
        }

        let mut prev_was_import = false;
        for (idx, stmt) in program.statements.iter().enumerate() {
            let is_import = matches!(stmt, Stmt::ImportDecl { .. });
            if idx > 0 && prev_was_import && !is_import {
                lines.push(String::new());
            }
            let is_block_decl = matches!(
                stmt,
                Stmt::FnDecl { .. } | Stmt::TypeDecl { .. } | Stmt::EngineDecl { .. }
            );
            if idx > 0 && is_block_decl && !lines.last().map(|l| l.is_empty()).unwrap_or(true) {
                lines.push(String::new());
            }
            Self::format_stmt(stmt, 0, &mut lines);
            if is_block_decl {
                lines.push(String::new());
            }
            prev_was_import = is_import;
        }

        while lines.last().map(|l| l.is_empty()).unwrap_or(false) {
            lines.pop();
        }
        let mut out = lines.join("\n");
        out.push('\n');
        out
    }

    fn format_stmt(stmt: &Stmt, indent: usize, out: &mut Vec<String>) {
        let pad = " ".repeat(indent * 4);
        match stmt {
            Stmt::ImportDecl { module_path, .. } => {
                out.push(format!("{}import {}", pad, module_path));
            }
            Stmt::VarDecl {
                name,
                mutable,
                type_annotation,
                initializer,
                ..
            } => {
                let kw = if *mutable { "mut" } else { "let" };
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
                    Self::format_expr(initializer)
                ));
            }
            Stmt::AssignStmt {
                target, op, value, ..
            } => {
                out.push(format!(
                    "{}{} {} {}",
                    pad,
                    Self::format_expr(target),
                    op,
                    Self::format_expr(value)
                ));
            }
            Stmt::IfStmt {
                branches,
                else_body,
                ..
            } => {
                for (i, b) in branches.iter().enumerate() {
                    let kw = if i == 0 { "if" } else { "elif" };
                    out.push(format!("{}{} {}:", pad, kw, Self::format_expr(&b.condition)));
                    for s in &b.body {
                        Self::format_stmt(s, indent + 1, out);
                    }
                }
                if let Some(eb) = else_body {
                    out.push(format!("{}else:", pad));
                    for s in eb {
                        Self::format_stmt(s, indent + 1, out);
                    }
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
                    Self::format_expr(iterable)
                ));
                for s in body {
                    Self::format_stmt(s, indent + 1, out);
                }
            }
            Stmt::WhileStmt {
                condition, body, ..
            } => {
                out.push(format!("{}while {}:", pad, Self::format_expr(condition)));
                for s in body {
                    Self::format_stmt(s, indent + 1, out);
                }
            }
            Stmt::FnDecl {
                name,
                params,
                return_type,
                body,
                ..
            } => {
                let ps: Vec<String> = params
                    .iter()
                    .map(|p| format!("{}: {}", p.name, p.type_annotation.display_name()))
                    .collect();
                let rt = match return_type {
                    Some(t) => format!(" -> {}", t.display_name()),
                    None => String::new(),
                };
                out.push(format!("{}fn {}({}){}:", pad, name, ps.join(", "), rt));
                for s in body {
                    Self::format_stmt(s, indent + 1, out);
                }
            }
            Stmt::ReturnStmt { value, .. } => match value {
                Some(v) => out.push(format!("{}return {}", pad, Self::format_expr(v))),
                None => out.push(format!("{}return", pad)),
            },
            Stmt::TypeDecl {
                decl_kind,
                name,
                fields,
                ..
            } => {
                out.push(format!("{}{} {}:", pad, decl_kind, name));
                let inner_pad = " ".repeat((indent + 1) * 4);
                for f in fields {
                    out.push(format!(
                        "{}{}: {}",
                        inner_pad,
                        f.name,
                        f.type_annotation.display_name()
                    ));
                }
            }
            Stmt::EngineDecl {
                decl_kind,
                name,
                properties,
                ..
            } => {
                out.push(format!("{}{} {} {{", pad, decl_kind, name));
                let inner_pad = " ".repeat((indent + 1) * 4);
                for p in properties {
                    out.push(format!(
                        "{}{}: {}",
                        inner_pad,
                        p.key,
                        Self::format_expr(&p.value)
                    ));
                }
                out.push(format!("{}}}", pad));
            }
            Stmt::ExprStmt { expression, .. } => {
                out.push(format!("{}{}", pad, Self::format_expr(expression)));
            }
        }
    }

    fn format_expr(expr: &Expr) -> String {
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
                LiteralValue::Str(s) => format!("\"{}\"", s.replace('\\', "\\\\").replace('"', "\\\"")),
            },
            Expr::Identifier { name, .. } => name.clone(),
            Expr::Unary { op, operand, .. } => {
                if op == "not" {
                    format!("not {}", Self::format_expr(operand))
                } else {
                    format!("{}{}", op, Self::format_expr(operand))
                }
            }
            Expr::Binary {
                op, left, right, ..
            } => format!(
                "{} {} {}",
                Self::format_expr(left),
                op,
                Self::format_expr(right)
            ),
            Expr::Call { callee, args, .. } => {
                let as_str: Vec<String> = args
                    .iter()
                    .map(|a| match &a.name {
                        Some(k) => format!("{}={}", k, Self::format_expr(&a.value)),
                        None => Self::format_expr(&a.value),
                    })
                    .collect();
                format!("{}({})", Self::format_expr(callee), as_str.join(", "))
            }
            Expr::Member {
                object, property, ..
            } => format!("{}.{}", Self::format_expr(object), property),
            Expr::Index { object, index, .. } => {
                format!("{}[{}]", Self::format_expr(object), Self::format_expr(index))
            }
            Expr::List { elements, .. } => {
                let es: Vec<String> = elements.iter().map(Self::format_expr).collect();
                format!("[{}]", es.join(", "))
            }
        }
    }
}
