use std::collections::HashMap;
use std::fs;
use std::path::PathBuf;

use crate::ast::{Expr, Program, Stmt};
use crate::diagnostics::{json_escape, CompilerDiagnostic, DiagnosticPhase};
use crate::lexer::Lexer;
use crate::parser::Parser;

#[derive(Debug, Clone)]
pub struct SymbolInfo {
    pub name: String,
    pub kind: String,
    pub obs_type: String,
    pub mutable: bool,
    pub scope: String,
    pub line: usize,
    pub column: usize,
    pub param_types: Vec<String>,
    pub fields: HashMap<String, String>,
    pub field_order: Vec<String>,
}

impl SymbolInfo {
    pub fn to_json(&self) -> String {
        let p_json: Vec<String> = self
            .param_types
            .iter()
            .map(|p| format!("\"{}\"", json_escape(p)))
            .collect();
        let f_json: Vec<String> = self
            .fields
            .iter()
            .map(|(k, v)| format!("\"{}\":\"{}\"", json_escape(k), json_escape(v)))
            .collect();
        format!(
            "{{\"name\":\"{}\",\"kind\":\"{}\",\"type\":\"{}\",\"mutable\":{},\"scope\":\"{}\",\"line\":{},\"column\":{},\"param_types\":[{}],\"fields\":{{{}}}}}",
            json_escape(&self.name),
            json_escape(&self.kind),
            json_escape(&self.obs_type),
            if self.mutable { "true" } else { "false" },
            json_escape(&self.scope),
            self.line,
            self.column,
            p_json.join(","),
            f_json.join(",")
        )
    }
}

struct Scope {
    name: String,
    symbols: HashMap<String, SymbolInfo>,
}

pub struct SemanticAnalyzer {
    source_lines: Vec<String>,
    filename: String,
    base_dir: Option<PathBuf>,
    scopes: Vec<Scope>,
    pub recorded_symbols: Vec<SymbolInfo>,
    current_fn_return: Option<String>,
    loaded_modules: Vec<String>,
}

impl SemanticAnalyzer {
    pub fn new(source: &str, filename: impl Into<String>, base_dir: Option<PathBuf>) -> Self {
        let normalized = source.replace("\r\n", "\n").replace('\r', "\n");
        let source_lines = normalized.split('\n').map(|s| s.to_string()).collect();
        let mut analyzer = Self {
            source_lines,
            filename: filename.into(),
            base_dir,
            scopes: vec![Scope {
                name: "global".to_string(),
                symbols: HashMap::new(),
            }],
            recorded_symbols: Vec::new(),
            current_fn_return: None,
            loaded_modules: Vec::new(),
        };
        analyzer.register_builtins();
        analyzer
    }

    fn register_builtins(&mut self) {
        let builtins: Vec<(&str, &str, Vec<&str>)> = vec![
            ("print", "Void", vec!["Any"]),
            ("range", "List[Int]", vec!["Int"]),
            ("len", "Int", vec!["Any"]),
            ("str", "String", vec!["Any"]),
            ("to_str", "String", vec!["Any"]),
            ("int", "Int", vec!["Any"]),
            ("float", "Float64", vec!["Any"]),
            ("abs", "Float64", vec!["Any"]),
            ("sqrt", "Float64", vec!["Float64"]),
            ("sin", "Float64", vec!["Float64"]),
            ("cos", "Float64", vec!["Float64"]),
            ("lerp", "Float64", vec!["Float64", "Float64", "Float64"]),
            ("clamp", "Float64", vec!["Float64", "Float64", "Float64"]),
            ("sum", "Float64", vec!["Any"]),
            ("min", "Float64", vec!["Any"]),
            ("max", "Float64", vec!["Any"]),
            ("tensor", "Tensor", vec!["Any"]),
            ("zeros", "Tensor", vec!["Int"]),
            ("ones", "Tensor", vec!["Int"]),
            // Generation 1 3D Math, ECS, Scene, Simulation & AGI Builtins
            ("vec2", "Vec2", vec!["Float64", "Float64"]),
            ("vec3", "Vec3", vec!["Float64", "Float64", "Float64"]),
            ("vec3_add", "Vec3", vec!["Vec3", "Vec3"]),
            ("vec3_sub", "Vec3", vec!["Vec3", "Vec3"]),
            ("vec3_scale", "Vec3", vec!["Vec3", "Float64"]),
            ("vec3_dot", "Float64", vec!["Vec3", "Vec3"]),
            ("vec3_cross", "Vec3", vec!["Vec3", "Vec3"]),
            ("vec3_length", "Float64", vec!["Vec3"]),
            ("vec3_normalize", "Vec3", vec!["Vec3"]),
            ("vec3_distance", "Float64", vec!["Vec3", "Vec3"]),
            ("quat_identity", "Quat", vec![]),
            ("mat4_identity", "Mat4", vec![]),
            ("ecs_spawn", "Entity", vec!["World", "String"]),
            ("ecs_add_component", "Bool", vec!["World", "Entity", "String", "Any"]),
            ("ecs_set_velocity", "Bool", vec!["World", "Entity", "Float64", "Float64", "Float64"]),
            ("ecs_query_count", "Int", vec!["World", "String"]),
            ("ecs_get_position", "Vec3", vec!["World", "Entity"]),
            ("spawn_dynamic_actor", "Entity", vec!["World", "String", "Float64", "Float64", "Float64", "Float64", "Float64", "Float64"]),
            ("scene_create", "Scene", vec!["String"]),
            ("scene_add_node", "Int", vec!["Scene", "String", "String", "Float64", "Float64", "Float64"]),
            ("scene_node_count", "Int", vec!["Scene"]),
            ("scene_export_gltf_summary", "String", vec!["Scene"]),
            ("create_default_stage", "Scene", vec!["String"]),
            ("sim_step", "Int", vec!["World", "Float64"]),
            ("sim_run_frames", "Int", vec!["World", "Int", "Float64"]),
            ("sim_checksum", "Int", vec!["World"]),
            ("step_deterministic_60hz", "Int", vec!["World", "Int"]),
            ("world_bind_agent", "Bool", vec!["World", "Agent"]),
            ("world_register_npc", "Entity", vec!["World", "NPC", "Float64", "Float64", "Float64"]),
            ("reason_decompose_goal", "List[String]", vec!["Agent", "String"]),
            ("reason_evaluate_plan", "Float64", vec!["Agent", "List[String]"]),
            ("plan_and_score", "Float64", vec!["Agent", "String"]),
            ("reason_reflect", "String", vec!["Agent", "String", "Float64"]),
            ("memory_store", "Int", vec!["Agent", "String", "String", "String"]),
            ("memory_recall", "String", vec!["Agent", "String"]),
            ("memory_search", "List[String]", vec!["Agent", "String"]),
            ("agent_execute_tool", "String", vec!["Agent", "String", "String"]),
            ("npc_perceive_and_act", "String", vec!["NPC", "World", "String"]),
            ("ai_generate_game_blueprint", "String", vec!["String", "String"]),
        ];

        for (name, ret, params) in builtins {
            let sym = SymbolInfo {
                name: name.to_string(),
                kind: "builtin".to_string(),
                obs_type: ret.to_string(),
                mutable: false,
                scope: "global".to_string(),
                line: 0,
                column: 0,
                param_types: params.into_iter().map(|s| s.to_string()).collect(),
                fields: HashMap::new(),
                field_order: Vec::new(),
            };
            self.scopes[0].symbols.insert(name.to_string(), sym.clone());
            self.recorded_symbols.push(sym);
        }

        // Builtin struct types
        let mut vec3_fields = HashMap::new();
        vec3_fields.insert("x".to_string(), "Float64".to_string());
        vec3_fields.insert("y".to_string(), "Float64".to_string());
        vec3_fields.insert("z".to_string(), "Float64".to_string());
        self.scopes[0].symbols.insert(
            "Vec3".to_string(),
            SymbolInfo {
                name: "Vec3".to_string(),
                kind: "struct".to_string(),
                obs_type: "Vec3".to_string(),
                mutable: false,
                scope: "global".to_string(),
                line: 0,
                column: 0,
                param_types: vec!["Float64".to_string(), "Float64".to_string(), "Float64".to_string()],
                fields: vec3_fields,
                field_order: vec!["x".to_string(), "y".to_string(), "z".to_string()],
            },
        );
    }

    fn source_line(&self, line: usize) -> Option<String> {
        if line >= 1 && line <= self.source_lines.len() {
            Some(self.source_lines[line - 1].clone())
        } else {
            None
        }
    }

    fn error(&self, line: usize, col: usize, msg: impl Into<String>) -> CompilerDiagnostic {
        CompilerDiagnostic::new(
            DiagnosticPhase::Semantic,
            msg,
            &self.filename,
            line,
            col,
            self.source_line(line),
        )
    }

    fn push_scope(&mut self, name: impl Into<String>) {
        self.scopes.push(Scope {
            name: name.into(),
            symbols: HashMap::new(),
        });
    }

    fn pop_scope(&mut self) {
        if self.scopes.len() > 1 {
            self.scopes.pop();
        }
    }

    fn define_symbol(&mut self, sym: SymbolInfo) {
        let cur = self.scopes.last_mut().unwrap();
        cur.symbols.insert(sym.name.clone(), sym.clone());
        self.recorded_symbols.push(sym);
    }

    fn resolve(&self, name: &str) -> Option<&SymbolInfo> {
        for sc in self.scopes.iter().rev() {
            if let Some(s) = sc.symbols.get(name) {
                return Some(s);
            }
        }
        None
    }

    fn types_compatible(expected: &str, actual: &str) -> bool {
        if expected == actual || expected == "Any" || actual == "Any" {
            return true;
        }
        if expected == "Float64" && actual == "Int" {
            return true;
        }
        if expected.starts_with("List[") && actual == "List[Any]" {
            return true;
        }
        false
    }

    pub fn analyze_and_inline_imports(&mut self, program: &mut Program) -> Result<(), CompilerDiagnostic> {
        // First inline multi-file imports if they resolve to local .obs files
        let mut expanded_stmts = Vec::new();
        for stmt in program.statements.drain(..) {
            if let Stmt::ImportDecl {
                ref module_path,
                line,
                column,
            } = stmt
            {
                if let Some(inlined) = self.try_load_module(module_path, line, column)? {
                    for s in inlined {
                        expanded_stmts.push(s);
                    }
                    continue;
                }
            }
            expanded_stmts.push(stmt);
        }
        program.statements = expanded_stmts;

        for stmt in &program.statements {
            self.check_stmt(stmt)?;
        }
        Ok(())
    }

    fn try_load_module(
        &mut self,
        module_path: &str,
        line: usize,
        column: usize,
    ) -> Result<Option<Vec<Stmt>>, CompilerDiagnostic> {
        if self.loaded_modules.contains(&module_path.to_string()) {
            return Ok(Some(Vec::new()));
        }
        let rel = format!("{}.obs", module_path.replace('.', "/"));
        let mut candidate_paths: Vec<PathBuf> = Vec::new();
        if let Some(ref base) = self.base_dir {
            candidate_paths.push(base.join(&rel));
        }

        // Standard library modules are already registered as builtins, so only inline local user modules
        let stdlib_names = [
            "core", "math", "collections", "io", "network", "ecs", "scene", "simulation",
            "graphics", "physics", "audio", "animation", "ai", "neural", "agents", "memory",
            "reasoning", "multimodal", "game",
        ];
        if stdlib_names.contains(&module_path) {
            self.loaded_modules.push(module_path.to_string());
            return Ok(None);
        }

        for cand in &candidate_paths {
            if cand.exists() {
                self.loaded_modules.push(module_path.to_string());
                let src = fs::read_to_string(cand).map_err(|e| {
                    self.error(line, column, format!("Failed to read module '{}': {}", module_path, e))
                })?;
                let fname = cand
                    .file_name()
                    .and_then(|n| n.to_str())
                    .unwrap_or(module_path);
                let toks = Lexer::new(&src, fname).tokenize()?;
                let mut prog = Parser::new(toks, &src, fname).parse()?;
                return Ok(Some(std::mem::take(&mut prog.statements)));
            }
        }

        Err(self.error(
            line,
            column,
            format!("Module '{}' not found in project or standard library", module_path),
        ))
    }

    fn check_stmt(&mut self, stmt: &Stmt) -> Result<(), CompilerDiagnostic> {
        match stmt {
            Stmt::ImportDecl { .. } => Ok(()),

            Stmt::VarDecl {
                name,
                mutable,
                type_annotation,
                initializer,
                line,
                column,
            } => {
                let actual_type = self.infer_expr(initializer)?;
                let declared_type = match type_annotation {
                    Some(ta) => {
                        let dt = ta.display_name();
                        if !Self::types_compatible(&dt, &actual_type) {
                            return Err(self.error(
                                *line,
                                *column,
                                format!(
                                    "Type mismatch in declaration of '{}': expected '{}', got '{}'",
                                    name, dt, actual_type
                                ),
                            ));
                        }
                        dt
                    }
                    None => actual_type,
                };
                let scope_name = self.scopes.last().unwrap().name.clone();
                self.define_symbol(SymbolInfo {
                    name: name.clone(),
                    kind: "variable".to_string(),
                    obs_type: declared_type,
                    mutable: *mutable,
                    scope: scope_name,
                    line: *line,
                    column: *column,
                    param_types: Vec::new(),
                    fields: HashMap::new(),
                    field_order: Vec::new(),
                });
                Ok(())
            }

            Stmt::AssignStmt {
                target,
                op,
                value,
                line,
                column,
            } => {
                let rhs_type = self.infer_expr(value)?;
                match target {
                    Expr::Identifier { name, .. } => {
                        let sym = self.resolve(name).cloned().ok_or_else(|| {
                            self.error(*line, *column, format!("Undefined variable '{}' in assignment", name))
                        })?;
                        if !sym.mutable {
                            return Err(self.error(
                                *line,
                                *column,
                                format!(
                                    "Cannot reassign immutable variable '{}' (declared with 'let'; use 'mut' instead)",
                                    name
                                ),
                            ));
                        }
                        if !Self::types_compatible(&sym.obs_type, &rhs_type) && op == "=" {
                            return Err(self.error(
                                *line,
                                *column,
                                format!(
                                    "Type mismatch assigning to '{}': expected '{}', got '{}'",
                                    name, sym.obs_type, rhs_type
                                ),
                            ));
                        }
                    }
                    Expr::Member { .. } | Expr::Index { .. } => {
                        let _ = self.infer_expr(target)?;
                    }
                    _ => {
                        return Err(self.error(*line, *column, "Invalid assignment target"));
                    }
                }
                Ok(())
            }

            Stmt::IfStmt {
                branches,
                else_body,
                ..
            } => {
                for b in branches {
                    let ctype = self.infer_expr(&b.condition)?;
                    if ctype != "Bool" && ctype != "Any" {
                        return Err(self.error(
                            b.line,
                            b.column,
                            format!("Condition in 'if'/'elif' must evaluate to 'Bool', got '{}'", ctype),
                        ));
                    }
                    self.push_scope("if");
                    for s in &b.body {
                        self.check_stmt(s)?;
                    }
                    self.pop_scope();
                }
                if let Some(eb) = else_body {
                    self.push_scope("else");
                    for s in eb {
                        self.check_stmt(s)?;
                    }
                    self.pop_scope();
                }
                Ok(())
            }

            Stmt::ForStmt {
                iterator_name,
                iterable,
                body,
                line,
                column,
            } => {
                let it_type = self.infer_expr(iterable)?;
                let elem_type = if it_type.starts_with("List[") && it_type.ends_with(']') {
                    it_type[5..it_type.len() - 1].to_string()
                } else if it_type == "Tensor" {
                    "Float64".to_string()
                } else if it_type == "Any" {
                    "Any".to_string()
                } else {
                    return Err(self.error(
                        *line,
                        *column,
                        format!("Expression of type '{}' is not iterable in 'for' loop", it_type),
                    ));
                };
                self.push_scope("for");
                let scope_name = self.scopes.last().unwrap().name.clone();
                self.define_symbol(SymbolInfo {
                    name: iterator_name.clone(),
                    kind: "variable".to_string(),
                    obs_type: elem_type,
                    mutable: false,
                    scope: scope_name,
                    line: *line,
                    column: *column,
                    param_types: Vec::new(),
                    fields: HashMap::new(),
                    field_order: Vec::new(),
                });
                for s in body {
                    self.check_stmt(s)?;
                }
                self.pop_scope();
                Ok(())
            }

            Stmt::WhileStmt {
                condition,
                body,
                line,
                column,
            } => {
                let ctype = self.infer_expr(condition)?;
                if ctype != "Bool" && ctype != "Any" {
                    return Err(self.error(
                        *line,
                        *column,
                        format!("Condition in 'while' loop must evaluate to 'Bool', got '{}'", ctype),
                    ));
                }
                self.push_scope("while");
                for s in body {
                    self.check_stmt(s)?;
                }
                self.pop_scope();
                Ok(())
            }

            Stmt::FnDecl {
                name,
                params,
                return_type,
                body,
                line,
                column,
            } => {
                let ret_str = return_type
                    .as_ref()
                    .map(|t| t.display_name())
                    .unwrap_or_else(|| "Void".to_string());
                let p_types: Vec<String> = params.iter().map(|p| p.type_annotation.display_name()).collect();
                let scope_name = self.scopes.last().unwrap().name.clone();
                self.define_symbol(SymbolInfo {
                    name: name.clone(),
                    kind: "function".to_string(),
                    obs_type: ret_str.clone(),
                    mutable: false,
                    scope: scope_name,
                    line: *line,
                    column: *column,
                    param_types: p_types,
                    fields: HashMap::new(),
                    field_order: Vec::new(),
                });

                self.push_scope(format!("fn:{}", name));
                let fn_scope = self.scopes.last().unwrap().name.clone();
                for p in params {
                    self.define_symbol(SymbolInfo {
                        name: p.name.clone(),
                        kind: "parameter".to_string(),
                        obs_type: p.type_annotation.display_name(),
                        mutable: false,
                        scope: fn_scope.clone(),
                        line: p.line,
                        column: p.column,
                        param_types: Vec::new(),
                        fields: HashMap::new(),
                        field_order: Vec::new(),
                    });
                }

                let prev_ret = self.current_fn_return.replace(ret_str);
                for s in body {
                    self.check_stmt(s)?;
                }
                self.current_fn_return = prev_ret;
                self.pop_scope();
                Ok(())
            }

            Stmt::ReturnStmt {
                value,
                line,
                column,
            } => {
                let expected = self
                    .current_fn_return
                    .clone()
                    .unwrap_or_else(|| "Void".to_string());
                match value {
                    Some(v) => {
                        let actual = self.infer_expr(v)?;
                        if !Self::types_compatible(&expected, &actual) {
                            return Err(self.error(
                                *line,
                                *column,
                                format!("Return type mismatch: expected '{}', got '{}'", expected, actual),
                            ));
                        }
                    }
                    None => {
                        if expected != "Void" && expected != "Any" {
                            return Err(self.error(
                                *line,
                                *column,
                                format!("Function expects return value of type '{}', got empty return", expected),
                            ));
                        }
                    }
                }
                Ok(())
            }

            Stmt::TypeDecl {
                decl_kind,
                name,
                fields,
                line,
                column,
            } => {
                let mut field_map = HashMap::new();
                let mut field_order = Vec::new();
                let mut param_types = Vec::new();
                for f in fields {
                    let ft = f.type_annotation.display_name();
                    field_map.insert(f.name.clone(), ft.clone());
                    field_order.push(f.name.clone());
                    param_types.push(ft);
                }
                let scope_name = self.scopes.last().unwrap().name.clone();
                self.define_symbol(SymbolInfo {
                    name: name.clone(),
                    kind: decl_kind.clone(),
                    obs_type: name.clone(),
                    mutable: false,
                    scope: scope_name,
                    line: *line,
                    column: *column,
                    param_types,
                    fields: field_map,
                    field_order,
                });
                Ok(())
            }

            Stmt::EngineDecl {
                decl_kind,
                name,
                properties,
                line,
                column,
            } => {
                let obs_type = match decl_kind.as_str() {
                    "world" => "World",
                    "agent" => "Agent",
                    "npc" => "NPC",
                    _ => "Any",
                };
                let mut field_map = HashMap::new();
                field_map.insert("name".to_string(), "String".to_string());
                if decl_kind == "world" {
                    field_map.insert("tick_count".to_string(), "Int".to_string());
                    field_map.insert("entity_count".to_string(), "Int".to_string());
                    field_map.insert("ai_controller".to_string(), "String".to_string());
                    field_map.insert("physics".to_string(), "String".to_string());
                    field_map.insert("weather".to_string(), "String".to_string());
                    field_map.insert("terrain".to_string(), "String".to_string());
                } else if decl_kind == "agent" {
                    field_map.insert("goal".to_string(), "String".to_string());
                    field_map.insert("control".to_string(), "String".to_string());
                    field_map.insert("memory_count".to_string(), "Int".to_string());
                } else if decl_kind == "npc" {
                    field_map.insert("behavior".to_string(), "String".to_string());
                    field_map.insert("state".to_string(), "String".to_string());
                    field_map.insert("last_action".to_string(), "String".to_string());
                }

                for prop in properties {
                    if decl_kind == "agent" && prop.key == "control" {
                        if let Expr::Identifier { name: ref cname, .. } = prop.value {
                            if matches!(
                                cname.as_str(),
                                "unrestricted_os" | "root_shell" | "host_filesystem" | "kernel_access"
                            ) {
                                return Err(self.error(
                                    prop.line,
                                    prop.column,
                                    format!(
                                        "AGI Permission Violation: Agent '{}' requested forbidden control scope '{}'",
                                        name, cname
                                    ),
                                ));
                            }
                        }
                    }
                    field_map.entry(prop.key.clone()).or_insert_with(|| "String".to_string());
                }

                let scope_name = self.scopes.last().unwrap().name.clone();
                self.define_symbol(SymbolInfo {
                    name: name.clone(),
                    kind: decl_kind.clone(),
                    obs_type: obs_type.to_string(),
                    mutable: true,
                    scope: scope_name,
                    line: *line,
                    column: *column,
                    param_types: Vec::new(),
                    fields: field_map,
                    field_order: Vec::new(),
                });
                Ok(())
            }

            Stmt::ExprStmt { expression, .. } => {
                let _ = self.infer_expr(expression)?;
                Ok(())
            }
        }
    }

    pub fn infer_expr(&self, expr: &Expr) -> Result<String, CompilerDiagnostic> {
        match expr {
            Expr::Literal { type_name, .. } => Ok(type_name.clone()),

            Expr::Identifier { name, line, column } => {
                if let Some(sym) = self.resolve(name) {
                    Ok(sym.obs_type.clone())
                } else {
                    Err(self.error(*line, *column, format!("Undefined identifier '{}'", name)))
                }
            }

            Expr::Unary {
                op,
                operand,
                line,
                column,
            } => {
                let t = self.infer_expr(operand)?;
                if op == "not" {
                    if t != "Bool" && t != "Any" {
                        return Err(self.error(
                            *line,
                            *column,
                            format!("Operator 'not' requires 'Bool', got '{}'", t),
                        ));
                    }
                    Ok("Bool".to_string())
                } else {
                    if t != "Int" && t != "Float64" && t != "Tensor" && t != "Any" {
                        return Err(self.error(
                            *line,
                            *column,
                            format!("Unary '{}' requires numeric or Tensor operand, got '{}'", op, t),
                        ));
                    }
                    Ok(t)
                }
            }

            Expr::Binary {
                op,
                left,
                right,
                line,
                column,
            } => {
                let lt = self.infer_expr(left)?;
                let rt = self.infer_expr(right)?;

                if op == "and" || op == "or" {
                    return Ok("Bool".to_string());
                }
                if matches!(op.as_str(), "==" | "!=" | "<" | "<=" | ">" | ">=") {
                    return Ok("Bool".to_string());
                }
                if op == "@" {
                    if (lt == "Tensor" || lt == "Any") && (rt == "Tensor" || rt == "Any") {
                        return Ok("Float64".to_string());
                    }
                    return Err(self.error(
                        *line,
                        *column,
                        format!("Matrix operator '@' requires Tensor operands, got '{}' and '{}'", lt, rt),
                    ));
                }
                if op == "+" && (lt == "String" || rt == "String") {
                    if !Self::types_compatible("String", &lt) || !Self::types_compatible("String", &rt) {
                        return Err(self.error(
                            *line,
                            *column,
                            format!("Cannot concatenate '{}' and '{}' without explicit str(...)", lt, rt),
                        ));
                    }
                    return Ok("String".to_string());
                }
                if lt == "Tensor" || rt == "Tensor" {
                    return Ok("Tensor".to_string());
                }
                if (lt == "Int" || lt == "Float64" || lt == "Any")
                    && (rt == "Int" || rt == "Float64" || rt == "Any")
                {
                    if lt == "Float64" || rt == "Float64" {
                        return Ok("Float64".to_string());
                    }
                    if lt == "Int" && rt == "Int" {
                        return Ok("Int".to_string());
                    }
                    return Ok("Any".to_string());
                }
                Err(self.error(
                    *line,
                    *column,
                    format!("Unsupported binary operator '{}' for types '{}' and '{}'", op, lt, rt),
                ))
            }

            Expr::List { elements, .. } => {
                if elements.is_empty() {
                    return Ok("List[Any]".to_string());
                }
                let first_t = self.infer_expr(&elements[0])?;
                for el in &elements[1..] {
                    let _ = self.infer_expr(el)?;
                }
                Ok(format!("List[{}]", first_t))
            }

            Expr::Index {
                object,
                index,
                line,
                column,
            } => {
                let obj_t = self.infer_expr(object)?;
                let idx_t = self.infer_expr(index)?;
                if idx_t != "Int" && idx_t != "Any" {
                    return Err(self.error(
                        *line,
                        *column,
                        format!("Index expression must be 'Int', got '{}'", idx_t),
                    ));
                }
                if obj_t.starts_with("List[") && obj_t.ends_with(']') {
                    return Ok(obj_t[5..obj_t.len() - 1].to_string());
                }
                if obj_t == "Tensor" {
                    return Ok("Float64".to_string());
                }
                Ok("Any".to_string())
            }

            Expr::Member {
                object,
                property,
                line,
                column,
            } => {
                let obj_t = self.infer_expr(object)?;
                if obj_t == "Tensor" {
                    if property == "shape" {
                        return Ok("List[Int]".to_string());
                    }
                    if property == "size" || property == "ndim" {
                        return Ok("Int".to_string());
                    }
                }
                if obj_t == "Entity" {
                    if property == "id" {
                        return Ok("Int".to_string());
                    }
                    if property == "name" || property == "tag" {
                        return Ok("String".to_string());
                    }
                }
                if obj_t == "Scene" {
                    if property == "name" || property == "gltf_version" {
                        return Ok("String".to_string());
                    }
                    if property == "node_count" {
                        return Ok("Int".to_string());
                    }
                }
                // Check if object is an identifier of a world/agent/npc or custom struct
                if let Expr::Identifier { name: ref id_name, .. } = **object {
                    if let Some(sym) = self.resolve(id_name) {
                        if let Some(ft) = sym.fields.get(property) {
                            return Ok(ft.clone());
                        }
                    }
                }
                if let Some(type_sym) = self.resolve(&obj_t) {
                    if let Some(ft) = type_sym.fields.get(property) {
                        return Ok(ft.clone());
                    }
                }
                if obj_t == "World" || obj_t == "Agent" || obj_t == "NPC" || obj_t == "Any" {
                    return Ok("Any".to_string());
                }
                Err(self.error(
                    *line,
                    *column,
                    format!("Type '{}' has no field '{}'", obj_t, property),
                ))
            }

            Expr::Call {
                callee,
                args,
                line,
                column,
            } => {
                let target_name = match &**callee {
                    Expr::Identifier { name, .. } => Some(name.as_str()),
                    Expr::Member { property, .. } => Some(property.as_str()),
                    _ => None,
                };
                if let Some(fn_name) = target_name {
                    let sym = self.resolve(fn_name).cloned().ok_or_else(|| {
                        self.error(*line, *column, format!("Undefined function or type '{}'", fn_name))
                    })?;
                    for a in args {
                        let _ = self.infer_expr(&a.value)?;
                    }
                    Ok(sym.obs_type)
                } else {
                    Err(self.error(*line, *column, "Callee must be a function or type identifier"))
                }
            }
        }
    }
}
