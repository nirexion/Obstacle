use std::collections::HashMap;
use std::fs;
use std::path::PathBuf;

use crate::ast::{Expr, Program, Stmt};
use crate::diagnostics::{json_escape, CompilerDiagnostic, DiagnosticPhase};
use crate::lexer::Lexer;
use crate::parser::Parser;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum OwnershipState {
    Owned,
    Moved,
    Released,
    BorrowedImm(usize),
    BorrowedMut,
}

impl OwnershipState {
    pub fn as_str(&self) -> &'static str {
        match self {
            OwnershipState::Owned => "owned",
            OwnershipState::Moved => "moved",
            OwnershipState::Released => "released",
            OwnershipState::BorrowedImm(_) => "borrowed",
            OwnershipState::BorrowedMut => "borrowed_change",
        }
    }
}

#[derive(Debug, Clone)]
pub struct SymbolInfo {
    pub name: String,
    pub kind: String,
    pub obs_type: String,
    pub mutable: bool,
    pub is_const: bool,
    pub ownership_state: OwnershipState,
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
            "{{\"name\":\"{}\",\"kind\":\"{}\",\"type\":\"{}\",\"mutable\":{},\"is_const\":{},\"ownership\":\"{}\",\"scope\":\"{}\",\"line\":{},\"column\":{},\"param_types\":[{}],\"fields\":{{{}}}}}",
            json_escape(&self.name),
            json_escape(&self.kind),
            json_escape(&self.obs_type),
            if self.mutable { "true" } else { "false" },
            if self.is_const { "true" } else { "false" },
            self.ownership_state.as_str(),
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
    active_generic_params: Vec<String>,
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
            active_generic_params: Vec::new(),
            loaded_modules: Vec::new(),
        };
        analyzer.register_builtins();
        analyzer
    }

    fn register_builtins(&mut self) {
        let builtins: Vec<(&str, &str, Vec<&str>)> = vec![
            // Primary v1.0 and v0.1 I/O & Core Builtins
            ("show", "Unit", vec!["Any"]),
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
            ("Tensor", "Tensor", vec!["Any"]),
            ("Vector", "Vec3", vec!["Float64", "Float64", "Float64"]),
            ("Some", "Option", vec!["Any"]),
            ("None", "Option", vec![]),
            ("Ok", "Result", vec!["Any"]),
            ("Err", "Result", vec!["Any"]),
            ("zeros", "Tensor", vec!["Int"]),
            ("ones", "Tensor", vec!["Int"]),
            // AI/AGI & Neural Builtins
            ("research", "Text", vec!["Text"]),
            ("infer", "Tensor", vec!["Any", "Any"]),
            ("train", "Float64", vec!["Any", "Int"]),
            // 3D Math, ECS, Scene, Simulation & AGI Builtins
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
            (
                "ecs_add_component",
                "Bool",
                vec!["World", "Entity", "String", "Any"],
            ),
            (
                "ecs_set_velocity",
                "Bool",
                vec!["World", "Entity", "Float64", "Float64", "Float64"],
            ),
            ("ecs_query_count", "Int", vec!["World", "String"]),
            ("ecs_get_position", "Vec3", vec!["World", "Entity"]),
            (
                "spawn_dynamic_actor",
                "Entity",
                vec![
                    "World", "String", "Float64", "Float64", "Float64", "Float64", "Float64",
                    "Float64",
                ],
            ),
            ("scene_create", "Scene", vec!["String"]),
            (
                "scene_add_node",
                "Int",
                vec!["Scene", "String", "String", "Float64", "Float64", "Float64"],
            ),
            ("scene_node_count", "Int", vec!["Scene"]),
            ("scene_export_gltf_summary", "String", vec!["Scene"]),
            ("create_default_stage", "Scene", vec!["String"]),
            ("sim_step", "Int", vec!["World", "Float64"]),
            ("sim_run_frames", "Int", vec!["World", "Int", "Float64"]),
            ("sim_checksum", "Int", vec!["World"]),
            ("step_deterministic_60hz", "Int", vec!["World", "Int"]),
            ("world_bind_agent", "Bool", vec!["World", "Agent"]),
            (
                "world_register_npc",
                "Entity",
                vec!["World", "NPC", "Float64", "Float64", "Float64"],
            ),
            (
                "reason_decompose_goal",
                "List[String]",
                vec!["Agent", "String"],
            ),
            (
                "reason_evaluate_plan",
                "Float64",
                vec!["Agent", "List[String]"],
            ),
            ("plan_and_score", "Float64", vec!["Agent", "String"]),
            (
                "reason_reflect",
                "String",
                vec!["Agent", "String", "Float64"],
            ),
            (
                "memory_store",
                "Int",
                vec!["Agent", "String", "String", "String"],
            ),
            ("memory_recall", "String", vec!["Agent", "String"]),
            ("memory_search", "List[String]", vec!["Agent", "String"]),
            (
                "agent_execute_tool",
                "String",
                vec!["Agent", "String", "String"],
            ),
            (
                "npc_perceive_and_act",
                "String",
                vec!["NPC", "World", "String"],
            ),
            (
                "ai_generate_game_blueprint",
                "String",
                vec!["String", "String"],
            ),
        ];

        for (name, ret, params) in builtins {
            let sym = SymbolInfo {
                name: name.to_string(),
                kind: "builtin".to_string(),
                obs_type: ret.to_string(),
                mutable: false,
                is_const: true,
                ownership_state: OwnershipState::Owned,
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
                is_const: true,
                ownership_state: OwnershipState::Owned,
                scope: "global".to_string(),
                line: 0,
                column: 0,
                param_types: vec![
                    "Float64".to_string(),
                    "Float64".to_string(),
                    "Float64".to_string(),
                ],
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

    fn resolve_mut(&mut self, name: &str) -> Option<&mut SymbolInfo> {
        for sc in self.scopes.iter_mut().rev() {
            if let Some(s) = sc.symbols.get_mut(name) {
                return Some(s);
            }
        }
        None
    }

    pub fn is_int_type(t: &str) -> bool {
        matches!(
            t,
            "Int"
                | "Int8"
                | "Int16"
                | "Int32"
                | "Int64"
                | "UInt8"
                | "UInt16"
                | "UInt32"
                | "UInt64"
                | "Byte"
        )
    }

    pub fn is_float_type(t: &str) -> bool {
        matches!(t, "Float" | "Float32" | "Float64")
    }

    pub fn is_numeric_type(t: &str) -> bool {
        Self::is_int_type(t) || Self::is_float_type(t)
    }

    pub fn is_text_type(t: &str) -> bool {
        matches!(t, "Text" | "String")
    }

    pub fn is_unit_type(t: &str) -> bool {
        matches!(t, "Unit" | "Void")
    }

    fn types_compatible(&self, expected: &str, actual: &str) -> bool {
        if expected == actual || expected == "Any" || actual == "Any" {
            return true;
        }
        if self
            .active_generic_params
            .iter()
            .any(|g| g == expected || g == actual)
        {
            return true;
        }
        if Self::is_int_type(expected) && Self::is_int_type(actual) {
            return true;
        }
        if Self::is_float_type(expected)
            && (Self::is_float_type(actual) || Self::is_int_type(actual))
        {
            return true;
        }
        if Self::is_text_type(expected) && Self::is_text_type(actual) {
            return true;
        }
        if Self::is_unit_type(expected) && Self::is_unit_type(actual) {
            return true;
        }
        if (expected.starts_with("Vector<") || expected == "Vec3")
            && (actual == "Vec3" || actual.starts_with("Vector<"))
        {
            return true;
        }
        if (expected.starts_with("Tensor") || expected == "Tensor")
            && (actual.starts_with("Tensor") || actual == "Tensor")
        {
            return true;
        }
        if (expected.starts_with("Array")
            || expected.starts_with("List")
            || expected.starts_with("Vector"))
            && (actual.starts_with("List[") || actual.starts_with("Array"))
        {
            return true;
        }
        if expected.starts_with("Option") && actual.starts_with("Option") {
            return true;
        }
        if expected.starts_with("Result") && actual.starts_with("Result") {
            return true;
        }
        if expected.starts_with("Pointer") && actual.starts_with("Pointer") {
            return true;
        }
        false
    }

    fn is_compile_time_const(&self, expr: &Expr) -> bool {
        match expr {
            Expr::Literal { .. } => true,
            Expr::Unary { operand, .. } => self.is_compile_time_const(operand),
            Expr::Binary { left, right, .. } => {
                self.is_compile_time_const(left) && self.is_compile_time_const(right)
            }
            Expr::Identifier { name, .. } => {
                self.resolve(name).map(|s| s.is_const).unwrap_or(false)
            }
            _ => false,
        }
    }

    pub fn analyze_and_inline_imports(
        &mut self,
        program: &mut Program,
    ) -> Result<(), CompilerDiagnostic> {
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
            candidate_paths.push(base.join(rel));
        }

        // All 22 official OBSTACLE v1.0 standard library modules + Generation 1 domain modules
        let stdlib_names = [
            "core",
            "math",
            "collections",
            "text",
            "io",
            "filesystem",
            "network",
            "time",
            "concurrency",
            "system",
            "process",
            "graphics",
            "physics",
            "audio",
            "animation",
            "scene",
            "game",
            "ai",
            "agents",
            "neural",
            "multimodal",
            "memory",
            "ecs",
            "simulation",
            "reasoning",
        ];
        let root_mod = module_path.split('.').next().unwrap_or(module_path);
        if stdlib_names.contains(&root_mod) {
            self.loaded_modules.push(module_path.to_string());
            return Ok(None);
        }

        for cand in &candidate_paths {
            if cand.exists() {
                self.loaded_modules.push(module_path.to_string());
                let src = fs::read_to_string(cand).map_err(|e| {
                    self.error(
                        line,
                        column,
                        format!("Failed to read module '{}': {}", module_path, e),
                    )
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
            format!(
                "Module '{}' not found in project or standard library",
                module_path
            ),
        ))
    }

    fn check_stmt(&mut self, stmt: &Stmt) -> Result<(), CompilerDiagnostic> {
        match stmt {
            Stmt::ImportDecl { .. } | Stmt::BreakStmt { .. } | Stmt::ContinueStmt { .. } => Ok(()),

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
                // If `change <ident> = <expr>` without a `: Type` annotation refers to an ALREADY declared variable,
                // validate it as a checked mutation of that existing variable!
                if decl_keyword == "change" && type_annotation.is_none() {
                    if let Some(existing) = self.resolve(name).cloned() {
                        if existing.kind == "variable" || existing.kind == "parameter" {
                            if existing.ownership_state == OwnershipState::Moved {
                                return Err(self.error(
                                    *line,
                                    *column,
                                    format!("Cannot mutate moved variable '{}'", name),
                                ));
                            }
                            if existing.ownership_state == OwnershipState::Released {
                                return Err(self.error(
                                    *line,
                                    *column,
                                    format!("Cannot mutate released resource '{}'", name),
                                ));
                            }
                            if !existing.mutable {
                                return Err(self.error(
                                    *line,
                                    *column,
                                    format!(
                                        "Cannot mutate immutable variable '{}' (declared with 'store' or 'seal'; declare with 'change' instead)",
                                        name
                                    ),
                                ));
                            }
                            let actual_type = self.infer_expr(initializer)?;
                            if !self.types_compatible(&existing.obs_type, &actual_type) {
                                return Err(self.error(
                                    *line,
                                    *column,
                                    format!(
                                        "Type mismatch mutating '{}': expected '{}', got '{}'",
                                        name, existing.obs_type, actual_type
                                    ),
                                ));
                            }
                            return Ok(());
                        }
                    }
                }

                if *is_const && !self.is_compile_time_const(initializer) {
                    return Err(self.error(
                        *line,
                        *column,
                        format!(
                            "Constant '{}' declared with 'seal' requires a compile-time constant initializer",
                            name
                        ),
                    ));
                }

                let actual_type = self.infer_expr(initializer)?;
                let declared_type = match type_annotation {
                    Some(ta) => {
                        let dt = ta.display_name();
                        if !self.types_compatible(&dt, &actual_type) {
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
                    None => {
                        if actual_type == "Int64"
                            && (decl_keyword == "let" || decl_keyword == "mut")
                        {
                            "Int".to_string()
                        } else {
                            actual_type
                        }
                    }
                };
                let scope_name = self.scopes.last().unwrap().name.clone();
                self.define_symbol(SymbolInfo {
                    name: name.clone(),
                    kind: if *is_const {
                        "constant".to_string()
                    } else {
                        "variable".to_string()
                    },
                    obs_type: declared_type,
                    mutable: *mutable,
                    is_const: *is_const,
                    ownership_state: OwnershipState::Owned,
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
                ..
            } => {
                let rhs_type = self.infer_expr(value)?;
                match target {
                    Expr::Identifier { name, .. } => {
                        let sym = self.resolve(name).cloned().ok_or_else(|| {
                            self.error(
                                *line,
                                *column,
                                format!("Undefined variable '{}' in assignment", name),
                            )
                        })?;
                        if sym.ownership_state == OwnershipState::Moved {
                            return Err(self.error(
                                *line,
                                *column,
                                format!("Cannot assign to moved variable '{}'", name),
                            ));
                        }
                        if sym.ownership_state == OwnershipState::Released {
                            return Err(self.error(
                                *line,
                                *column,
                                format!("Cannot assign to released resource '{}'", name),
                            ));
                        }
                        if !sym.mutable {
                            return Err(self.error(
                                *line,
                                *column,
                                format!(
                                    "Cannot reassign immutable variable '{}' (declared with 'let'/'store'/'seal'; use 'change' or 'mut' instead)",
                                    name
                                ),
                            ));
                        }
                        if !self.types_compatible(&sym.obs_type, &rhs_type) && op == "=" {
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
                            format!(
                                "Condition in 'when'/'if' must evaluate to 'Bool', got '{}'",
                                ctype
                            ),
                        ));
                    }
                    self.push_scope("when");
                    for s in &b.body {
                        self.check_stmt(s)?;
                    }
                    self.pop_scope();
                }
                if let Some(eb) = else_body {
                    self.push_scope("otherwise");
                    for s in eb {
                        self.check_stmt(s)?;
                    }
                    self.pop_scope();
                }
                Ok(())
            }

            Stmt::MatchStmt {
                subject,
                arms,
                line,
                column,
            } => {
                let subj_type = self.infer_expr(subject)?;
                if arms.is_empty() {
                    return Err(self.error(
                        *line,
                        *column,
                        "Match statement must have at least one arm",
                    ));
                }
                for arm in arms {
                    if let Some(ref pat) = arm.pattern {
                        let pat_type = self.infer_expr(pat)?;
                        if !self.types_compatible(&subj_type, &pat_type) {
                            return Err(self.error(
                                arm.line,
                                arm.column,
                                format!(
                                    "Match pattern type '{}' is incompatible with subject type '{}'",
                                    pat_type, subj_type
                                ),
                            ));
                        }
                    }
                    self.push_scope("match_arm");
                    for s in &arm.body {
                        self.check_stmt(s)?;
                    }
                    self.pop_scope();
                }
                Ok(())
            }

            Stmt::LoopStmt { body, .. } => {
                self.push_scope("loop");
                for s in body {
                    self.check_stmt(s)?;
                }
                self.pop_scope();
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
                } else if it_type == "Range" {
                    "Int64".to_string()
                } else if it_type.starts_with("Array<")
                    || it_type.starts_with("Vector<")
                    || it_type.starts_with("Tensor")
                {
                    "Float64".to_string()
                } else if it_type == "Any" {
                    "Any".to_string()
                } else {
                    return Err(self.error(
                        *line,
                        *column,
                        format!(
                            "Expression of type '{}' is not iterable in 'for' loop",
                            it_type
                        ),
                    ));
                };
                self.push_scope("for");
                let scope_name = self.scopes.last().unwrap().name.clone();
                self.define_symbol(SymbolInfo {
                    name: iterator_name.clone(),
                    kind: "variable".to_string(),
                    obs_type: elem_type,
                    mutable: false,
                    is_const: false,
                    ownership_state: OwnershipState::Owned,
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
                        format!(
                            "Condition in 'while' loop must evaluate to 'Bool', got '{}'",
                            ctype
                        ),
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
                generic_params,
                params,
                return_type,
                body,
                line,
                column,
                ..
            } => {
                let ret_str = return_type
                    .as_ref()
                    .map(|t| t.display_name())
                    .unwrap_or_else(|| "Unit".to_string());
                let p_types: Vec<String> = params
                    .iter()
                    .map(|p| p.type_annotation.display_name())
                    .collect();
                let scope_name = self.scopes.last().unwrap().name.clone();
                self.define_symbol(SymbolInfo {
                    name: name.clone(),
                    kind: "function".to_string(),
                    obs_type: ret_str.clone(),
                    mutable: false,
                    is_const: false,
                    ownership_state: OwnershipState::Owned,
                    scope: scope_name,
                    line: *line,
                    column: *column,
                    param_types: p_types,
                    fields: HashMap::new(),
                    field_order: Vec::new(),
                });

                self.push_scope(format!("action:{}", name));
                let prev_generics =
                    std::mem::replace(&mut self.active_generic_params, generic_params.clone());
                let fn_scope = self.scopes.last().unwrap().name.clone();
                for p in params {
                    self.define_symbol(SymbolInfo {
                        name: p.name.clone(),
                        kind: "parameter".to_string(),
                        obs_type: p.type_annotation.display_name(),
                        mutable: false,
                        is_const: false,
                        ownership_state: OwnershipState::Owned,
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
                self.active_generic_params = prev_generics;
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
                    .unwrap_or_else(|| "Unit".to_string());
                match value {
                    Some(v) => {
                        let actual = self.infer_expr(v)?;
                        if !self.types_compatible(&expected, &actual) {
                            return Err(self.error(
                                *line,
                                *column,
                                format!(
                                    "Return type mismatch: expected '{}', got '{}'",
                                    expected, actual
                                ),
                            ));
                        }
                    }
                    None => {
                        if !Self::is_unit_type(&expected) && expected != "Any" {
                            return Err(self.error(
                                *line,
                                *column,
                                format!(
                                    "Action expects return value of type '{}', got empty return",
                                    expected
                                ),
                            ));
                        }
                    }
                }
                Ok(())
            }

            Stmt::AttemptStmt {
                try_body,
                error_ident,
                rescue_body,
                ensure_body,
                line,
                column,
            } => {
                self.push_scope("attempt");
                for s in try_body {
                    self.check_stmt(s)?;
                }
                self.pop_scope();

                self.push_scope("rescue");
                if let Some(ref err_name) = error_ident {
                    let mut err_fields = HashMap::new();
                    err_fields.insert("message".to_string(), "Text".to_string());
                    err_fields.insert("code".to_string(), "Int32".to_string());
                    self.define_symbol(SymbolInfo {
                        name: err_name.clone(),
                        kind: "variable".to_string(),
                        obs_type: "Error".to_string(),
                        mutable: false,
                        is_const: false,
                        ownership_state: OwnershipState::Owned,
                        scope: "rescue".to_string(),
                        line: *line,
                        column: *column,
                        param_types: Vec::new(),
                        fields: err_fields,
                        field_order: vec!["message".to_string(), "code".to_string()],
                    });
                }
                for s in rescue_body {
                    self.check_stmt(s)?;
                }
                self.pop_scope();

                if let Some(eb) = ensure_body {
                    self.push_scope("ensure");
                    for s in eb {
                        self.check_stmt(s)?;
                    }
                    self.pop_scope();
                }
                Ok(())
            }

            Stmt::RaiseStmt { error_expr, .. } => {
                let _ = self.infer_expr(error_expr)?;
                Ok(())
            }

            Stmt::ReleaseStmt {
                target_name,
                line,
                column,
            } => {
                let state = match self.resolve(target_name) {
                    Some(s) => s.ownership_state.clone(),
                    None => {
                        return Err(self.error(
                            *line,
                            *column,
                            format!(
                                "Undefined resource '{}' in 'release' statement",
                                target_name
                            ),
                        ))
                    }
                };
                match state {
                    OwnershipState::Moved => {
                        return Err(self.error(
                            *line,
                            *column,
                            format!(
                                "Cannot release '{}': ownership was already moved with 'own'",
                                target_name
                            ),
                        ));
                    }
                    OwnershipState::Released => {
                        return Err(self.error(
                            *line,
                            *column,
                            format!(
                                "Double release rejected: resource '{}' was already released",
                                target_name
                            ),
                        ));
                    }
                    OwnershipState::BorrowedImm(n) if n > 0 => {
                        return Err(self.error(
                            *line,
                            *column,
                            format!(
                                "Cannot release '{}' while active immutable borrows exist",
                                target_name
                            ),
                        ));
                    }
                    OwnershipState::BorrowedMut => {
                        return Err(self.error(
                            *line,
                            *column,
                            format!(
                                "Cannot release '{}' while an active mutable borrow exists",
                                target_name
                            ),
                        ));
                    }
                    _ => {}
                }
                if let Some(sym) = self.resolve_mut(target_name) {
                    sym.ownership_state = OwnershipState::Released;
                }
                Ok(())
            }

            Stmt::BlockStmt {
                block_kind, body, ..
            } => {
                self.push_scope(block_kind.clone());
                for s in body {
                    self.check_stmt(s)?;
                }
                self.pop_scope();
                Ok(())
            }

            Stmt::TypeDecl {
                decl_kind,
                name,
                generic_params,
                fields,
                methods,
                line,
                column,
                ..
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
                if decl_kind != "implement" {
                    self.define_symbol(SymbolInfo {
                        name: name.clone(),
                        kind: decl_kind.clone(),
                        obs_type: name.clone(),
                        mutable: false,
                        is_const: true,
                        ownership_state: OwnershipState::Owned,
                        scope: scope_name,
                        line: *line,
                        column: *column,
                        param_types,
                        fields: field_map,
                        field_order,
                    });
                }
                let prev_generics =
                    std::mem::replace(&mut self.active_generic_params, generic_params.clone());
                for m in methods {
                    self.check_stmt(m)?;
                }
                self.active_generic_params = prev_generics;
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
                    "network" => "Network",
                    "model" => "Model",
                    "entity" => "Entity",
                    "scene" => "Scene",
                    "system" => "System",
                    "npc" => "NPC",
                    _ => "Any",
                };
                let mut field_map = HashMap::new();
                field_map.insert("name".to_string(), "Text".to_string());
                if decl_kind == "world" {
                    field_map.insert("tick_count".to_string(), "Int".to_string());
                    field_map.insert("entity_count".to_string(), "Int".to_string());
                    field_map.insert("ai_controller".to_string(), "Text".to_string());
                    field_map.insert("physics".to_string(), "Text".to_string());
                    field_map.insert("weather".to_string(), "Text".to_string());
                    field_map.insert("terrain".to_string(), "Text".to_string());
                    field_map.insert("scene".to_string(), "Text".to_string());
                } else if decl_kind == "agent" {
                    field_map.insert("goal".to_string(), "Text".to_string());
                    field_map.insert("control".to_string(), "Text".to_string());
                    field_map.insert("autonomy".to_string(), "Text".to_string());
                    field_map.insert("memory_count".to_string(), "Int".to_string());
                } else if decl_kind == "network" {
                    field_map.insert("architecture".to_string(), "Text".to_string());
                    field_map.insert("optimizer".to_string(), "Text".to_string());
                    field_map.insert("epochs".to_string(), "Int".to_string());
                } else if decl_kind == "entity" {
                    field_map.insert("id".to_string(), "Int".to_string());
                    field_map.insert("tag".to_string(), "Text".to_string());
                } else if decl_kind == "npc" {
                    field_map.insert("behavior".to_string(), "Text".to_string());
                    field_map.insert("state".to_string(), "Text".to_string());
                    field_map.insert("last_action".to_string(), "Text".to_string());
                }

                for prop in properties {
                    if decl_kind == "agent" && (prop.key == "control" || prop.key == "autonomy") {
                        if let Expr::Identifier {
                            name: ref cname, ..
                        } = prop.value
                        {
                            if matches!(
                                cname.as_str(),
                                "unrestricted_os"
                                    | "root_shell"
                                    | "host_filesystem"
                                    | "kernel_access"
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
                    field_map
                        .entry(prop.key.clone())
                        .or_insert_with(|| "Text".to_string());
                }

                let scope_name = self.scopes.last().unwrap().name.clone();
                self.define_symbol(SymbolInfo {
                    name: name.clone(),
                    kind: decl_kind.clone(),
                    obs_type: obs_type.to_string(),
                    mutable: true,
                    is_const: false,
                    ownership_state: OwnershipState::Owned,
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

    pub fn infer_expr(&mut self, expr: &Expr) -> Result<String, CompilerDiagnostic> {
        match expr {
            Expr::Literal { type_name, .. } => Ok(type_name.clone()),

            Expr::Identifier { name, line, column } => {
                if let Some(sym) = self.resolve(name) {
                    if sym.ownership_state == OwnershipState::Moved {
                        return Err(self.error(
                            *line,
                            *column,
                            format!(
                                "Use of moved value '{}' after ownership transfer ('own')",
                                name
                            ),
                        ));
                    }
                    if sym.ownership_state == OwnershipState::Released {
                        return Err(self.error(
                            *line,
                            *column,
                            format!("Use of released resource '{}' after 'release'", name),
                        ));
                    }
                    Ok(sym.obs_type.clone())
                } else {
                    Err(self.error(*line, *column, format!("Undefined identifier '{}'", name)))
                }
            }

            Expr::Ownership {
                mode,
                operand,
                line,
                column,
            } => {
                let inner_type = self.infer_expr(operand)?;
                if let Expr::Identifier {
                    name: ref target_name,
                    ..
                } = **operand
                {
                    let (cur_state, is_mut) = match self.resolve(target_name) {
                        Some(s) => (s.ownership_state.clone(), s.mutable),
                        None => (OwnershipState::Owned, false),
                    };
                    match mode.as_str() {
                        "own" => {
                            if matches!(
                                cur_state,
                                OwnershipState::BorrowedImm(_) | OwnershipState::BorrowedMut
                            ) {
                                return Err(self.error(
                                    *line,
                                    *column,
                                    format!(
                                        "Cannot move '{}' with 'own' while it is currently borrowed",
                                        target_name
                                    ),
                                ));
                            }
                            if let Some(s) = self.resolve_mut(target_name) {
                                s.ownership_state = OwnershipState::Moved;
                            }
                        }
                        "borrow" => {
                            if cur_state == OwnershipState::BorrowedMut {
                                return Err(self.error(
                                    *line,
                                    *column,
                                    format!(
                                        "Cannot immutably borrow '{}' while it is mutably borrowed",
                                        target_name
                                    ),
                                ));
                            }
                            let next_count = match cur_state {
                                OwnershipState::BorrowedImm(n) => n + 1,
                                _ => 1,
                            };
                            if let Some(s) = self.resolve_mut(target_name) {
                                s.ownership_state = OwnershipState::BorrowedImm(next_count);
                            }
                        }
                        "borrow_change" => {
                            if !is_mut {
                                return Err(self.error(
                                    *line,
                                    *column,
                                    format!(
                                        "Cannot mutably borrow ('borrow change') immutable binding '{}'",
                                        target_name
                                    ),
                                ));
                            }
                            if cur_state != OwnershipState::Owned {
                                return Err(self.error(
                                    *line,
                                    *column,
                                    format!(
                                        "Cannot mutably borrow '{}' while it is already borrowed",
                                        target_name
                                    ),
                                ));
                            }
                            if let Some(s) = self.resolve_mut(target_name) {
                                s.ownership_state = OwnershipState::BorrowedMut;
                            }
                        }
                        _ => {}
                    }
                }
                Ok(inner_type)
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
                } else if matches!(
                    op.as_str(),
                    "await" | "spawn" | "join" | "atomic" | "recover"
                ) {
                    Ok(t)
                } else if op == "~" {
                    if !Self::is_int_type(&t) && t != "Any" {
                        return Err(self.error(
                            *line,
                            *column,
                            format!("Bitwise '~' requires integer operand, got '{}'", t),
                        ));
                    }
                    Ok(t)
                } else {
                    if !Self::is_numeric_type(&t) && !t.starts_with("Tensor") && t != "Any" {
                        return Err(self.error(
                            *line,
                            *column,
                            format!(
                                "Unary '{}' requires numeric or Tensor operand, got '{}'",
                                op, t
                            ),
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
                if op == "|>" {
                    return Ok(rt);
                }
                if op == "??" {
                    return Ok(rt);
                }
                if matches!(op.as_str(), "==" | "!=" | "<" | "<=" | ">" | ">=") {
                    return Ok("Bool".to_string());
                }
                if matches!(op.as_str(), "&" | "|" | "^" | "<<" | ">>") {
                    if (Self::is_int_type(&lt) || lt == "Any")
                        && (Self::is_int_type(&rt) || rt == "Any")
                    {
                        return Ok(lt);
                    }
                    return Err(self.error(
                        *line,
                        *column,
                        format!(
                            "Bitwise operator '{}' requires integer operands, got '{}' and '{}'",
                            op, lt, rt
                        ),
                    ));
                }
                if op == "@" {
                    if (lt.starts_with("Tensor") || lt == "Any")
                        && (rt.starts_with("Tensor") || rt == "Any")
                    {
                        return Ok("Float64".to_string());
                    }
                    return Err(self.error(
                        *line,
                        *column,
                        format!(
                            "Matrix operator '@' requires Tensor operands, got '{}' and '{}'",
                            lt, rt
                        ),
                    ));
                }
                if op == "+" && (Self::is_text_type(&lt) || Self::is_text_type(&rt)) {
                    if !self.types_compatible("Text", &lt) || !self.types_compatible("Text", &rt) {
                        return Err(self.error(
                            *line,
                            *column,
                            format!(
                                "Cannot concatenate '{}' and '{}' without explicit str(...)",
                                lt, rt
                            ),
                        ));
                    }
                    return Ok(lt);
                }
                if lt.starts_with("Tensor") || rt.starts_with("Tensor") {
                    return Ok("Tensor".to_string());
                }
                if (Self::is_numeric_type(&lt) || lt == "Any")
                    && (Self::is_numeric_type(&rt) || rt == "Any")
                {
                    if Self::is_float_type(&lt) {
                        return Ok(lt);
                    }
                    if Self::is_float_type(&rt) {
                        return Ok(rt);
                    }
                    if Self::is_int_type(&lt) && Self::is_int_type(&rt) {
                        return Ok(lt);
                    }
                    return Ok("Any".to_string());
                }
                Err(self.error(
                    *line,
                    *column,
                    format!(
                        "Unsupported binary operator '{}' for types '{}' and '{}'",
                        op, lt, rt
                    ),
                ))
            }

            Expr::Range {
                start,
                end,
                line,
                column,
                ..
            } => {
                let st = self.infer_expr(start)?;
                let et = self.infer_expr(end)?;
                if (!Self::is_int_type(&st) && st != "Any")
                    || (!Self::is_int_type(&et) && et != "Any")
                {
                    return Err(self.error(
                        *line,
                        *column,
                        format!("Range bounds must be integers, got '{}' and '{}'", st, et),
                    ));
                }
                Ok("List[Int]".to_string())
            }

            Expr::Cast {
                expr: inner,
                target_type,
                ..
            } => {
                let _ = self.infer_expr(inner)?;
                Ok(target_type.display_name())
            }

            Expr::TryPropagate { expr: inner, .. } => {
                let inner_t = self.infer_expr(inner)?;
                if inner_t.starts_with("Result<") || inner_t.starts_with("Option<") {
                    return Ok("Any".to_string());
                }
                Ok(inner_t)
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
                if !Self::is_int_type(&idx_t) && idx_t != "Any" {
                    return Err(self.error(
                        *line,
                        *column,
                        format!("Index expression must be 'Int', got '{}'", idx_t),
                    ));
                }
                if obj_t.starts_with("List[") && obj_t.ends_with(']') {
                    return Ok(obj_t[5..obj_t.len() - 1].to_string());
                }
                if obj_t.starts_with("Tensor") {
                    return Ok("Float64".to_string());
                }
                Ok("Any".to_string())
            }

            Expr::Member {
                object,
                property,
                line,
                column,
                ..
            } => {
                let obj_t = self.infer_expr(object)?;
                if obj_t.starts_with("Tensor") {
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
                        return Ok("Text".to_string());
                    }
                }
                if obj_t == "Scene" {
                    if property == "name" || property == "gltf_version" {
                        return Ok("Text".to_string());
                    }
                    if property == "node_count" {
                        return Ok("Int".to_string());
                    }
                }
                if obj_t == "Error" && property == "message" {
                    return Ok("Text".to_string());
                }
                if let Expr::Identifier {
                    name: ref id_name, ..
                } = **object
                {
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
                if matches!(
                    obj_t.as_str(),
                    "World"
                        | "Agent"
                        | "Network"
                        | "Model"
                        | "Entity"
                        | "Scene"
                        | "System"
                        | "NPC"
                        | "Any"
                ) {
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
                ..
            } => {
                let target_name = match &**callee {
                    Expr::Identifier { name, .. } => Some(name.clone()),
                    Expr::Member { property, .. } => Some(property.clone()),
                    _ => None,
                };
                if let Some(fn_name) = target_name {
                    let sym = self.resolve(&fn_name).cloned().ok_or_else(|| {
                        self.error(
                            *line,
                            *column,
                            format!("Undefined function or type '{}'", fn_name),
                        )
                    })?;
                    for a in args {
                        let _ = self.infer_expr(&a.value)?;
                    }
                    Ok(sym.obs_type)
                } else {
                    Err(self.error(
                        *line,
                        *column,
                        "Callee must be a function or type identifier",
                    ))
                }
            }
        }
    }
}
