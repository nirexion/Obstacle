use crate::ast::{Expr, LiteralValue, Program, Stmt};
use crate::diagnostics::json_escape;

#[derive(Debug, Clone)]
pub struct OBIRInstruction {
    pub opcode: String,
    pub dest: Option<String>,
    pub operands: Vec<String>,
    pub type_tag: String,
    pub line: usize,
    pub column: usize,
}

impl OBIRInstruction {
    pub fn format_line(&self) -> String {
        let ops = self.operands.join(", ");
        if self.opcode == "LABEL" {
            let lbl = self
                .dest
                .as_deref()
                .unwrap_or_else(|| self.operands.first().map(|s| s.as_str()).unwrap_or("L"));
            return format!("{}:", lbl);
        }
        if let Some(ref d) = self.dest {
            format!("  {}:{} = {} {}", d, self.type_tag, self.opcode, ops)
                .trim_end()
                .to_string()
        } else {
            format!("  {} {}", self.opcode, ops).trim_end().to_string()
        }
    }

    pub fn to_json(&self) -> String {
        let dest_json = match &self.dest {
            Some(d) => format!("\"{}\"", json_escape(d)),
            None => "null".to_string(),
        };
        let ops_json: Vec<String> = self
            .operands
            .iter()
            .map(|o| format!("\"{}\"", json_escape(o)))
            .collect();
        format!(
            "{{\"opcode\":\"{}\",\"op\":\"{}\",\"dest\":{},\"dst\":{},\"operands\":[{}],\"args\":[{}],\"type_tag\":\"{}\",\"line\":{},\"column\":{},\"formatted\":\"{}\"}}",
            json_escape(&self.opcode),
            json_escape(&self.opcode),
            dest_json,
            dest_json,
            ops_json.join(","),
            ops_json.join(","),
            json_escape(&self.type_tag),
            self.line,
            self.column,
            json_escape(&self.format_line())
        )
    }
}

#[derive(Debug, Clone)]
pub struct OBIRTypeDef {
    pub name: String,
    pub field_names: Vec<String>,
    pub field_types: Vec<String>,
    pub line: usize,
    pub column: usize,
}

impl OBIRTypeDef {
    pub fn to_json(&self) -> String {
        let fn_json: Vec<String> = self
            .field_names
            .iter()
            .map(|f| format!("\"{}\"", json_escape(f)))
            .collect();
        let ft_json: Vec<String> = self
            .field_types
            .iter()
            .map(|t| format!("\"{}\"", json_escape(t)))
            .collect();
        format!(
            "{{\"name\":\"{}\",\"field_names\":[{}],\"field_types\":[{}],\"line\":{},\"column\":{}}}",
            json_escape(&self.name),
            fn_json.join(","),
            ft_json.join(","),
            self.line,
            self.column
        )
    }
}

#[derive(Debug, Clone)]
pub struct OBIRFunction {
    pub name: String,
    pub params: Vec<String>,
    pub param_types: Vec<String>,
    pub return_type: String,
    pub instructions: Vec<OBIRInstruction>,
    pub line: usize,
    pub column: usize,
}

impl OBIRFunction {
    pub fn to_json(&self) -> String {
        let p_json: Vec<String> = self
            .params
            .iter()
            .map(|p| format!("\"{}\"", json_escape(p)))
            .collect();
        let pt_json: Vec<String> = self
            .param_types
            .iter()
            .map(|t| format!("\"{}\"", json_escape(t)))
            .collect();
        let ins_json: Vec<String> = self.instructions.iter().map(|i| i.to_json()).collect();
        format!(
            "{{\"name\":\"{}\",\"params\":[{}],\"param_types\":[{}],\"return_type\":\"{}\",\"instructions\":[{}],\"line\":{},\"column\":{}}}",
            json_escape(&self.name),
            p_json.join(","),
            pt_json.join(","),
            json_escape(&self.return_type),
            ins_json.join(","),
            self.line,
            self.column
        )
    }
}

#[derive(Debug, Clone)]
pub struct OBIRModule {
    pub obir_version: String,
    pub name: String,
    pub types: Vec<OBIRTypeDef>,
    pub functions: Vec<OBIRFunction>,
    pub entry_instructions: Vec<OBIRInstruction>,
    pub instructions: Vec<OBIRInstruction>,
}

impl OBIRModule {
    pub fn format_ir(&self) -> String {
        let header = format!(
            "; === OBIR Module: {} (v{}) ===",
            self.name, self.obir_version
        );
        let lines: Vec<String> = self.instructions.iter().map(|i| i.format_line()).collect();
        format!("{}\n{}", header, lines.join("\n"))
    }

    pub fn to_json(&self) -> String {
        let types_entries: Vec<String> = self
            .types
            .iter()
            .map(|t| format!("\"{}\":{}", json_escape(&t.name), t.to_json()))
            .collect();
        let fn_entries: Vec<String> = self
            .functions
            .iter()
            .map(|f| format!("\"{}\":{}", json_escape(&f.name), f.to_json()))
            .collect();
        let entry_json: Vec<String> = self.entry_instructions.iter().map(|i| i.to_json()).collect();
        let all_json: Vec<String> = self.instructions.iter().map(|i| i.to_json()).collect();
        let text_str = self.format_ir();
        format!(
            "{{\"obir_version\":\"{}\",\"name\":\"{}\",\"module\":\"{}\",\"types\":{{{}}},\"functions\":{{{}}},\"entry_instructions\":[{}],\"instructions\":[{}],\"text\":\"{}\"}}",
            json_escape(&self.obir_version),
            json_escape(&self.name),
            json_escape(&self.name),
            types_entries.join(","),
            fn_entries.join(","),
            entry_json.join(","),
            all_json.join(","),
            json_escape(&text_str)
        )
    }

    pub fn serialize_obir_file(&self) -> String {
        format!(
            "{}\n\n; === OBIR_JSON_PAYLOAD ===\n{}\n",
            self.format_ir(),
            self.to_json()
        )
    }
}

pub struct OBIRGenerator {
    temp_counter: usize,
    label_counter: usize,
}

impl OBIRGenerator {
    pub fn new() -> Self {
        Self {
            temp_counter: 0,
            label_counter: 0,
        }
    }

    fn next_temp(&mut self) -> String {
        self.temp_counter += 1;
        format!("%t{}", self.temp_counter)
    }

    fn next_label(&mut self, prefix: &str) -> String {
        self.label_counter += 1;
        format!("L_{}_{}", prefix, self.label_counter)
    }

    pub fn generate(&mut self, program: &Program) -> OBIRModule {
        let mod_name = program
            .module_name
            .clone()
            .unwrap_or_else(|| "Main".to_string());

        let mut types = Vec::new();
        let mut functions = Vec::new();
        let mut entry_instructions = Vec::new();
        let mut all_instructions = Vec::new();

        all_instructions.push(OBIRInstruction {
            opcode: "LABEL".to_string(),
            dest: Some(format!("module.{}", mod_name)),
            operands: Vec::new(),
            type_tag: "Module".to_string(),
            line: program.line,
            column: program.column,
        });

        // 1. Emit custom types and functions first
        for stmt in &program.statements {
            match stmt {
                Stmt::TypeDecl {
                    name,
                    fields,
                    line,
                    column,
                    ..
                } => {
                    let field_names: Vec<String> = fields.iter().map(|f| f.name.clone()).collect();
                    let field_types: Vec<String> = fields
                        .iter()
                        .map(|f| f.type_annotation.display_name())
                        .collect();
                    let specs: Vec<String> = field_names
                        .iter()
                        .zip(field_types.iter())
                        .map(|(n, t)| format!("{}:{}", n, t))
                        .collect();
                    types.push(OBIRTypeDef {
                        name: name.clone(),
                        field_names,
                        field_types,
                        line: *line,
                        column: *column,
                    });
                    all_instructions.push(OBIRInstruction {
                        opcode: "DEF_TYPE".to_string(),
                        dest: Some(name.clone()),
                        operands: specs,
                        type_tag: "Type".to_string(),
                        line: *line,
                        column: *column,
                    });
                }
                Stmt::FnDecl {
                    name,
                    params,
                    return_type,
                    body,
                    line,
                    column,
                } => {
                    let p_names: Vec<String> = params.iter().map(|p| p.name.clone()).collect();
                    let p_types: Vec<String> = params
                        .iter()
                        .map(|p| p.type_annotation.display_name())
                        .collect();
                    let ret_t = return_type
                        .as_ref()
                        .map(|t| t.display_name())
                        .unwrap_or_else(|| "Void".to_string());

                    let mut fn_insts = Vec::new();
                    for s in body {
                        self.lower_stmt(s, &mut fn_insts);
                    }
                    let ends_with_ret = fn_insts
                        .last()
                        .map(|i| i.opcode == "RET" || i.opcode == "RET_VOID")
                        .unwrap_or(false);
                    if !ends_with_ret {
                        fn_insts.push(OBIRInstruction {
                            opcode: "RET_VOID".to_string(),
                            dest: None,
                            operands: Vec::new(),
                            type_tag: "Void".to_string(),
                            line: *line,
                            column: *column,
                        });
                    }

                    all_instructions.push(OBIRInstruction {
                        opcode: "LABEL".to_string(),
                        dest: Some(format!("fn.{}() -> {}", name, ret_t)),
                        operands: Vec::new(),
                        type_tag: ret_t.clone(),
                        line: *line,
                        column: *column,
                    });
                    for fi in &fn_insts {
                        all_instructions.push(fi.clone());
                    }
                    all_instructions.push(OBIRInstruction {
                        opcode: "END_FN".to_string(),
                        dest: None,
                        operands: vec![name.clone()],
                        type_tag: "Void".to_string(),
                        line: *line,
                        column: *column,
                    });

                    functions.push(OBIRFunction {
                        name: name.clone(),
                        params: p_names,
                        param_types: p_types,
                        return_type: ret_t,
                        instructions: fn_insts,
                        line: *line,
                        column: *column,
                    });
                }
                _ => {}
            }
        }

        // 2. Emit top-level entry instruction stream
        let entry_lbl = OBIRInstruction {
            opcode: "LABEL".to_string(),
            dest: Some(format!("entry.{}", mod_name)),
            operands: Vec::new(),
            type_tag: "Module".to_string(),
            line: program.line,
            column: program.column,
        };
        entry_instructions.push(entry_lbl.clone());

        for stmt in &program.statements {
            if !matches!(stmt, Stmt::TypeDecl { .. } | Stmt::FnDecl { .. } | Stmt::ImportDecl { .. }) {
                self.lower_stmt(stmt, &mut entry_instructions);
            }
        }

        entry_instructions.push(OBIRInstruction {
            opcode: "HALT".to_string(),
            dest: None,
            operands: Vec::new(),
            type_tag: "Void".to_string(),
            line: program.line,
            column: program.column,
        });

        for ei in &entry_instructions {
            all_instructions.push(ei.clone());
        }

        OBIRModule {
            obir_version: "0.1.0".to_string(),
            name: mod_name,
            types,
            functions,
            entry_instructions,
            instructions: all_instructions,
        }
    }

    fn lower_stmt(&mut self, stmt: &Stmt, out: &mut Vec<OBIRInstruction>) {
        match stmt {
            Stmt::ImportDecl { .. } | Stmt::TypeDecl { .. } | Stmt::FnDecl { .. } => {}

            Stmt::VarDecl {
                name,
                mutable,
                initializer,
                line,
                column,
                ..
            } => {
                let init_reg = self.lower_expr(initializer, out);
                out.push(OBIRInstruction {
                    opcode: if *mutable {
                        "MUT_ALLOC".to_string()
                    } else {
                        "LET_BIND".to_string()
                    },
                    dest: Some(format!("%{}", name)),
                    operands: vec![init_reg],
                    type_tag: "Any".to_string(),
                    line: *line,
                    column: *column,
                });
            }

            Stmt::AssignStmt {
                target,
                op,
                value,
                line,
                column,
            } => {
                let rhs_reg = self.lower_expr(value, out);
                match target {
                    Expr::Identifier { name, .. } => {
                        let final_reg = if op == "=" {
                            rhs_reg
                        } else {
                            let cur_reg = self.next_temp();
                            out.push(OBIRInstruction {
                                opcode: "LOAD".to_string(),
                                dest: Some(cur_reg.clone()),
                                operands: vec![format!("%{}", name)],
                                type_tag: "Any".to_string(),
                                line: *line,
                                column: *column,
                            });
                            let bin_op = match op.as_str() {
                                "+=" => "ADD",
                                "-=" => "SUB",
                                "*=" => "MUL",
                                "/=" => "DIV",
                                _ => "ADD",
                            };
                            let comb = self.next_temp();
                            out.push(OBIRInstruction {
                                opcode: bin_op.to_string(),
                                dest: Some(comb.clone()),
                                operands: vec![cur_reg, rhs_reg],
                                type_tag: "Any".to_string(),
                                line: *line,
                                column: *column,
                            });
                            comb
                        };
                        out.push(OBIRInstruction {
                            opcode: "STORE".to_string(),
                            dest: Some(format!("%{}", name)),
                            operands: vec![final_reg],
                            type_tag: "Any".to_string(),
                            line: *line,
                            column: *column,
                        });
                    }
                    Expr::Member {
                        object, property, ..
                    } => {
                        let obj_reg = self.lower_expr(object, out);
                        out.push(OBIRInstruction {
                            opcode: "SET_FIELD".to_string(),
                            dest: Some(obj_reg),
                            operands: vec![property.clone(), rhs_reg],
                            type_tag: "Void".to_string(),
                            line: *line,
                            column: *column,
                        });
                    }
                    Expr::Index { object, index, .. } => {
                        let obj_reg = self.lower_expr(object, out);
                        let idx_reg = self.lower_expr(index, out);
                        out.push(OBIRInstruction {
                            opcode: "INDEX_SET".to_string(),
                            dest: Some(obj_reg),
                            operands: vec![idx_reg, rhs_reg],
                            type_tag: "Void".to_string(),
                            line: *line,
                            column: *column,
                        });
                    }
                    _ => {}
                }
            }

            Stmt::IfStmt {
                branches,
                else_body,
                line,
                column,
            } => {
                let end_lbl = self.next_label("endif");
                for (idx, branch) in branches.iter().enumerate() {
                    let next_lbl = self.next_label(&format!("branch_{}", idx));
                    let cond_reg = self.lower_expr(&branch.condition, out);
                    out.push(OBIRInstruction {
                        opcode: "BRANCH_FALSE".to_string(),
                        dest: None,
                        operands: vec![cond_reg, next_lbl.clone()],
                        type_tag: "Void".to_string(),
                        line: branch.line,
                        column: branch.column,
                    });
                    for s in &branch.body {
                        self.lower_stmt(s, out);
                    }
                    out.push(OBIRInstruction {
                        opcode: "JUMP".to_string(),
                        dest: None,
                        operands: vec![end_lbl.clone()],
                        type_tag: "Void".to_string(),
                        line: branch.line,
                        column: branch.column,
                    });
                    out.push(OBIRInstruction {
                        opcode: "LABEL".to_string(),
                        dest: Some(next_lbl),
                        operands: Vec::new(),
                        type_tag: "Branch".to_string(),
                        line: branch.line,
                        column: branch.column,
                    });
                }
                if let Some(eb) = else_body {
                    for s in eb {
                        self.lower_stmt(s, out);
                    }
                }
                out.push(OBIRInstruction {
                    opcode: "LABEL".to_string(),
                    dest: Some(end_lbl),
                    operands: Vec::new(),
                    type_tag: "Branch".to_string(),
                    line: *line,
                    column: *column,
                });
            }

            Stmt::ForStmt {
                iterator_name,
                iterable,
                body,
                line,
                column,
            } => {
                let seq_reg = self.lower_expr(iterable, out);
                let len_reg = self.next_temp();
                out.push(OBIRInstruction {
                    opcode: "ITER_LEN".to_string(),
                    dest: Some(len_reg.clone()),
                    operands: vec![seq_reg.clone()],
                    type_tag: "Int".to_string(),
                    line: *line,
                    column: *column,
                });
                let zero_reg = self.next_temp();
                out.push(OBIRInstruction {
                    opcode: "CONST_INT".to_string(),
                    dest: Some(zero_reg.clone()),
                    operands: vec!["0".to_string()],
                    type_tag: "Int".to_string(),
                    line: *line,
                    column: *column,
                });
                let idx_var = format!("%__idx_{}", self.temp_counter);
                out.push(OBIRInstruction {
                    opcode: "MUT_ALLOC".to_string(),
                    dest: Some(idx_var.clone()),
                    operands: vec![zero_reg],
                    type_tag: "Int".to_string(),
                    line: *line,
                    column: *column,
                });

                let loop_start = self.next_label("for_start");
                let loop_end = self.next_label("for_end");
                out.push(OBIRInstruction {
                    opcode: "LABEL".to_string(),
                    dest: Some(loop_start.clone()),
                    operands: Vec::new(),
                    type_tag: "Loop".to_string(),
                    line: *line,
                    column: *column,
                });

                let cur_idx = self.next_temp();
                out.push(OBIRInstruction {
                    opcode: "LOAD".to_string(),
                    dest: Some(cur_idx.clone()),
                    operands: vec![idx_var.clone()],
                    type_tag: "Int".to_string(),
                    line: *line,
                    column: *column,
                });
                let cond_reg = self.next_temp();
                out.push(OBIRInstruction {
                    opcode: "CMP_LT".to_string(),
                    dest: Some(cond_reg.clone()),
                    operands: vec![cur_idx.clone(), len_reg],
                    type_tag: "Bool".to_string(),
                    line: *line,
                    column: *column,
                });
                out.push(OBIRInstruction {
                    opcode: "BRANCH_FALSE".to_string(),
                    dest: None,
                    operands: vec![cond_reg, loop_end.clone()],
                    type_tag: "Void".to_string(),
                    line: *line,
                    column: *column,
                });

                let elem_reg = self.next_temp();
                out.push(OBIRInstruction {
                    opcode: "INDEX_GET".to_string(),
                    dest: Some(elem_reg.clone()),
                    operands: vec![seq_reg, cur_idx.clone()],
                    type_tag: "Any".to_string(),
                    line: *line,
                    column: *column,
                });
                out.push(OBIRInstruction {
                    opcode: "LET_BIND".to_string(),
                    dest: Some(format!("%{}", iterator_name)),
                    operands: vec![elem_reg],
                    type_tag: "Any".to_string(),
                    line: *line,
                    column: *column,
                });

                for s in body {
                    self.lower_stmt(s, out);
                }

                let one_reg = self.next_temp();
                out.push(OBIRInstruction {
                    opcode: "CONST_INT".to_string(),
                    dest: Some(one_reg.clone()),
                    operands: vec!["1".to_string()],
                    type_tag: "Int".to_string(),
                    line: *line,
                    column: *column,
                });
                let next_idx = self.next_temp();
                out.push(OBIRInstruction {
                    opcode: "ADD".to_string(),
                    dest: Some(next_idx.clone()),
                    operands: vec![cur_idx, one_reg],
                    type_tag: "Int".to_string(),
                    line: *line,
                    column: *column,
                });
                out.push(OBIRInstruction {
                    opcode: "STORE".to_string(),
                    dest: Some(idx_var),
                    operands: vec![next_idx],
                    type_tag: "Int".to_string(),
                    line: *line,
                    column: *column,
                });
                out.push(OBIRInstruction {
                    opcode: "JUMP".to_string(),
                    dest: None,
                    operands: vec![loop_start],
                    type_tag: "Void".to_string(),
                    line: *line,
                    column: *column,
                });
                out.push(OBIRInstruction {
                    opcode: "LABEL".to_string(),
                    dest: Some(loop_end),
                    operands: Vec::new(),
                    type_tag: "Loop".to_string(),
                    line: *line,
                    column: *column,
                });
            }

            Stmt::WhileStmt {
                condition,
                body,
                line,
                column,
            } => {
                let start_lbl = self.next_label("while_start");
                let end_lbl = self.next_label("while_end");
                out.push(OBIRInstruction {
                    opcode: "LABEL".to_string(),
                    dest: Some(start_lbl.clone()),
                    operands: Vec::new(),
                    type_tag: "Loop".to_string(),
                    line: *line,
                    column: *column,
                });
                let cond_reg = self.lower_expr(condition, out);
                out.push(OBIRInstruction {
                    opcode: "BRANCH_FALSE".to_string(),
                    dest: None,
                    operands: vec![cond_reg, end_lbl.clone()],
                    type_tag: "Void".to_string(),
                    line: *line,
                    column: *column,
                });
                for s in body {
                    self.lower_stmt(s, out);
                }
                out.push(OBIRInstruction {
                    opcode: "JUMP".to_string(),
                    dest: None,
                    operands: vec![start_lbl],
                    type_tag: "Void".to_string(),
                    line: *line,
                    column: *column,
                });
                out.push(OBIRInstruction {
                    opcode: "LABEL".to_string(),
                    dest: Some(end_lbl),
                    operands: Vec::new(),
                    type_tag: "Loop".to_string(),
                    line: *line,
                    column: *column,
                });
            }

            Stmt::ReturnStmt {
                value,
                line,
                column,
            } => match value {
                Some(v) => {
                    let r = self.lower_expr(v, out);
                    out.push(OBIRInstruction {
                        opcode: "RET".to_string(),
                        dest: None,
                        operands: vec![r],
                        type_tag: "Any".to_string(),
                        line: *line,
                        column: *column,
                    });
                }
                None => {
                    out.push(OBIRInstruction {
                        opcode: "RET_VOID".to_string(),
                        dest: None,
                        operands: Vec::new(),
                        type_tag: "Void".to_string(),
                        line: *line,
                        column: *column,
                    });
                }
            },

            Stmt::EngineDecl {
                decl_kind,
                name,
                properties,
                line,
                column,
            } => {
                let mut args = vec![decl_kind.clone()];
                for prop in properties {
                    let val_reg = match &prop.value {
                        Expr::Identifier { name: id_name, .. } => {
                            let r = self.next_temp();
                            out.push(OBIRInstruction {
                                opcode: "CONST_STR".to_string(),
                                dest: Some(r.clone()),
                                operands: vec![id_name.clone()],
                                type_tag: "String".to_string(),
                                line: prop.line,
                                column: prop.column,
                            });
                            r
                        }
                        Expr::List { elements, .. } => {
                            let mut el_regs = Vec::new();
                            for el in elements {
                                if let Expr::Identifier { name: el_id, .. } = el {
                                    let r = self.next_temp();
                                    out.push(OBIRInstruction {
                                        opcode: "CONST_STR".to_string(),
                                        dest: Some(r.clone()),
                                        operands: vec![el_id.clone()],
                                        type_tag: "String".to_string(),
                                        line: el.line(),
                                        column: el.column(),
                                    });
                                    el_regs.push(r);
                                } else {
                                    el_regs.push(self.lower_expr(el, out));
                                }
                            }
                            let lr = self.next_temp();
                            out.push(OBIRInstruction {
                                opcode: "LIST_NEW".to_string(),
                                dest: Some(lr.clone()),
                                operands: el_regs,
                                type_tag: "List".to_string(),
                                line: prop.line,
                                column: prop.column,
                            });
                            lr
                        }
                        other => self.lower_expr(other, out),
                    };
                    args.push(format!("{}={}", prop.key, val_reg));
                }
                out.push(OBIRInstruction {
                    opcode: "DECL_ENGINE".to_string(),
                    dest: Some(name.clone()),
                    operands: args,
                    type_tag: decl_kind.clone(),
                    line: *line,
                    column: *column,
                });
            }

            Stmt::ExprStmt { expression, .. } => {
                let _ = self.lower_expr(expression, out);
            }
        }
    }

    fn lower_expr(&mut self, expr: &Expr, out: &mut Vec<OBIRInstruction>) -> String {
        match expr {
            Expr::Literal {
                value,
                type_name,
                line,
                column,
            } => {
                let dst = self.next_temp();
                let (op, operand) = match value {
                    LiteralValue::Int(i) => ("CONST_INT", i.to_string()),
                    LiteralValue::Float(f) => {
                        let s = if f.fract() == 0.0 {
                            format!("{:.1}", f)
                        } else {
                            f.to_string()
                        };
                        ("CONST_FLOAT", s)
                    }
                    LiteralValue::Bool(b) => (
                        "CONST_BOOL",
                        if *b { "true" } else { "false" }.to_string(),
                    ),
                    LiteralValue::Str(s) => ("CONST_STR", s.clone()),
                };
                out.push(OBIRInstruction {
                    opcode: op.to_string(),
                    dest: Some(dst.clone()),
                    operands: vec![operand],
                    type_tag: type_name.clone(),
                    line: *line,
                    column: *column,
                });
                dst
            }

            Expr::Identifier { name, line, column } => {
                let dst = self.next_temp();
                out.push(OBIRInstruction {
                    opcode: "LOAD".to_string(),
                    dest: Some(dst.clone()),
                    operands: vec![format!("%{}", name)],
                    type_tag: "Any".to_string(),
                    line: *line,
                    column: *column,
                });
                dst
            }

            Expr::Unary {
                op,
                operand,
                line,
                column,
            } => {
                let inner = self.lower_expr(operand, out);
                let dst = self.next_temp();
                out.push(OBIRInstruction {
                    opcode: "UNARY_OP".to_string(),
                    dest: Some(dst.clone()),
                    operands: vec![op.clone(), inner],
                    type_tag: "Any".to_string(),
                    line: *line,
                    column: *column,
                });
                dst
            }

            Expr::Binary {
                op,
                left,
                right,
                line,
                column,
            } => {
                let l_reg = self.lower_expr(left, out);
                let r_reg = self.lower_expr(right, out);
                let dst = self.next_temp();
                let opcode = match op.as_str() {
                    "+" => "ADD",
                    "-" => "SUB",
                    "*" => "MUL",
                    "/" => "DIV",
                    "%" => "MOD",
                    "**" => "POW",
                    "@" => "MATMUL",
                    "==" => "CMP_EQ",
                    "!=" => "CMP_NEQ",
                    "<" => "CMP_LT",
                    "<=" => "CMP_LTE",
                    ">" => "CMP_GT",
                    ">=" => "CMP_GTE",
                    "and" => "AND",
                    "or" => "OR",
                    _ => "ADD",
                };
                out.push(OBIRInstruction {
                    opcode: opcode.to_string(),
                    dest: Some(dst.clone()),
                    operands: vec![l_reg, r_reg],
                    type_tag: "Any".to_string(),
                    line: *line,
                    column: *column,
                });
                dst
            }

            Expr::List {
                elements,
                line,
                column,
            } => {
                let mut el_regs = Vec::new();
                for el in elements {
                    el_regs.push(self.lower_expr(el, out));
                }
                let dst = self.next_temp();
                out.push(OBIRInstruction {
                    opcode: "LIST_NEW".to_string(),
                    dest: Some(dst.clone()),
                    operands: el_regs,
                    type_tag: "List".to_string(),
                    line: *line,
                    column: *column,
                });
                dst
            }

            Expr::Index {
                object,
                index,
                line,
                column,
            } => {
                let obj_reg = self.lower_expr(object, out);
                let idx_reg = self.lower_expr(index, out);
                let dst = self.next_temp();
                out.push(OBIRInstruction {
                    opcode: "INDEX_GET".to_string(),
                    dest: Some(dst.clone()),
                    operands: vec![obj_reg, idx_reg],
                    type_tag: "Any".to_string(),
                    line: *line,
                    column: *column,
                });
                dst
            }

            Expr::Member {
                object,
                property,
                line,
                column,
            } => {
                let obj_reg = self.lower_expr(object, out);
                let dst = self.next_temp();
                out.push(OBIRInstruction {
                    opcode: "GET_FIELD".to_string(),
                    dest: Some(dst.clone()),
                    operands: vec![obj_reg, property.clone()],
                    type_tag: "Any".to_string(),
                    line: *line,
                    column: *column,
                });
                dst
            }

            Expr::Call {
                callee,
                args,
                line,
                column,
            } => {
                let fn_name = match &**callee {
                    Expr::Identifier { name, .. } => name.clone(),
                    Expr::Member { property, .. } => property.clone(),
                    _ => "unknown".to_string(),
                };
                if fn_name == "tensor" && args.len() == 1 {
                    let arg_reg = self.lower_expr(&args[0].value, out);
                    let dst = self.next_temp();
                    out.push(OBIRInstruction {
                        opcode: "TENSOR_NEW".to_string(),
                        dest: Some(dst.clone()),
                        operands: vec![arg_reg],
                        type_tag: "Tensor".to_string(),
                        line: *line,
                        column: *column,
                    });
                    return dst;
                }
                let mut operands = vec![fn_name];
                for a in args {
                    let r = self.lower_expr(&a.value, out);
                    if let Some(ref k) = a.name {
                        operands.push(format!("{}={}", k, r));
                    } else {
                        operands.push(r);
                    }
                }
                let dst = self.next_temp();
                out.push(OBIRInstruction {
                    opcode: "CALL".to_string(),
                    dest: Some(dst.clone()),
                    operands,
                    type_tag: "Any".to_string(),
                    line: *line,
                    column: *column,
                });
                dst
            }
        }
    }
}
