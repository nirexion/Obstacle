pub mod ast;
pub mod c_abi;
pub mod diagnostics;
pub mod formatter;
pub mod lexer;
pub mod obir;
pub mod parser;
pub mod semantic;

use std::path::{Path, PathBuf};

use ast::Program;
use c_abi::{CppVmRuntime, VmExecutionOutput};
use diagnostics::CompilerDiagnostic;
use lexer::{Lexer, Token};
use obir::{OBIRGenerator, OBIRModule};
use parser::Parser;
use semantic::{SemanticAnalyzer, SymbolInfo};

#[derive(Debug)]
pub struct CompilationBundle {
    pub filename: String,
    pub tokens: Vec<Token>,
    pub ast: Program,
    pub symbols: Vec<SymbolInfo>,
    pub obir: OBIRModule,
}

impl CompilationBundle {
    pub fn to_pipeline_json(&self, exec: Option<&VmExecutionOutput>) -> String {
        let tok_json: Vec<String> = self
            .tokens
            .iter()
            .filter(|t| t.kind != lexer::TokenType::EOF)
            .map(|t| t.to_json())
            .collect();
        let sym_json: Vec<String> = self.symbols.iter().map(|s| s.to_json()).collect();
        let exec_field = match exec {
            Some(e) => e.execution_json.clone(),
            None => "null".to_string(),
        };
        format!(
            "{{\"success\":true,\"engine\":\"Native Rust Compiler (rustc 1.75) + C++20 OBIR VM (ABI v1.0.0)\",\"tokens\":[{}],\"ast\":{},\"symbols\":[{}],\"obir\":{},\"execution\":{},\"diagnostics\":[]}}",
            tok_json.join(","),
            self.ast.to_json(),
            sym_json.join(","),
            self.obir.to_json(),
            exec_field
        )
    }
}

pub fn compile_source(
    source: &str,
    filename: &str,
    base_dir: Option<PathBuf>,
) -> Result<CompilationBundle, CompilerDiagnostic> {
    let tokens = Lexer::new(source, filename).tokenize()?;
    let mut ast = Parser::new(tokens.clone(), source, filename).parse()?;
    let mut analyzer = SemanticAnalyzer::new(source, filename, base_dir);
    analyzer.analyze_and_inline_imports(&mut ast)?;
    let obir = OBIRGenerator::new().generate(&ast);

    // Validate generated OBIR through the C++20 VM C ABI contract
    let mut vm = CppVmRuntime::new();
    vm.validate_obir(&obir.to_json(), filename)?;

    Ok(CompilationBundle {
        filename: filename.to_string(),
        tokens,
        ast,
        symbols: analyzer.recorded_symbols,
        obir,
    })
}

pub fn compile_and_execute(
    source: &str,
    filename: &str,
    base_dir: Option<PathBuf>,
) -> Result<(CompilationBundle, VmExecutionOutput), (Option<CompilationBundle>, CompilerDiagnostic)> {
    let bundle = match compile_source(source, filename, base_dir) {
        Ok(b) => b,
        Err(diag) => return Err((None, diag)),
    };
    let mut vm = CppVmRuntime::new();
    match vm.execute_obir(&bundle.obir.to_json(), filename) {
        Ok(exec) => Ok((bundle, exec)),
        Err(diag) => Err((Some(bundle), diag)),
    }
}

pub fn format_failure_pipeline_json(
    source: &str,
    filename: &str,
    partial_bundle: Option<&CompilationBundle>,
    diag: &CompilerDiagnostic,
) -> String {
    let tok_json: Vec<String> = match partial_bundle {
        Some(b) => b
            .tokens
            .iter()
            .filter(|t| t.kind != lexer::TokenType::EOF)
            .map(|t| t.to_json())
            .collect(),
        None => Lexer::new(source, filename)
            .tokenize()
            .unwrap_or_default()
            .iter()
            .filter(|t| t.kind != lexer::TokenType::EOF)
            .map(|t| t.to_json())
            .collect(),
    };
    let ast_json = partial_bundle
        .map(|b| b.ast.to_json())
        .unwrap_or_else(|| "null".to_string());
    let sym_json: Vec<String> = partial_bundle
        .map(|b| b.symbols.iter().map(|s| s.to_json()).collect())
        .unwrap_or_default();
    let obir_json = partial_bundle
        .map(|b| b.obir.to_json())
        .unwrap_or_else(|| "null".to_string());
    format!(
        "{{\"success\":false,\"engine\":\"Native Rust Compiler (rustc 1.75) + C++20 OBIR VM (ABI v1.0.0)\",\"tokens\":[{}],\"ast\":{},\"symbols\":[{}],\"obir\":{},\"execution\":null,\"diagnostics\":[{}]}}",
        tok_json.join(","),
        ast_json,
        sym_json.join(","),
        obir_json,
        diag.to_json()
    )
}

pub fn basename_str(p: &Path) -> String {
    p.file_name()
        .and_then(|n| n.to_str())
        .unwrap_or("<module>")
        .to_string()
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;
    use std::process::Command;

    #[test]
    fn test_c_abi_version_and_handshake() {
        assert_eq!(CppVmRuntime::abi_version(), 0x00010000);
        assert!(CppVmRuntime::version_string().contains("C++20 OBIR Virtual Machine"));
    }

    #[test]
    fn test_native_lexer_indentation_and_arrows() {
        let src = "fn add(a: Int, b: Int) -> Int:\n    return a + b\nprint(add(10, 20))\n";
        let toks = Lexer::new(src, "add.obs").tokenize().expect("lex succeeds");
        assert!(toks.iter().any(|t| t.kind == lexer::TokenType::ARROW));
        assert!(toks.iter().any(|t| t.kind == lexer::TokenType::INDENT));
        assert!(toks.iter().any(|t| t.kind == lexer::TokenType::DEDENT));
    }

    #[test]
    fn test_compile_and_execute_existing_obstacle_examples() {
        let manifest_dir = Path::new(env!("CARGO_MANIFEST_DIR"));
        let examples_dir = manifest_dir.join("../../examples");

        let cases: Vec<(&str, &str)> = vec![
            ("hello.obs", "Welcome to OBSTACLE"),
            ("acceptance_sum.obs", "30"),
            ("variables_reassignment.obs", "Final score: 320"),
            ("arithmetic_precedence.obs", "2 + 3 * 4 = 14"),
            ("conditionals.obs", "Rank S (Bonus)"),
            ("nested_blocks.obs", "Nested block total: 51"),
            ("loops.obs", "0\n1\n2\n3\n4"),
            ("factorial.obs", "120"),
            ("agi_world_simulation.obs", "World: FantasyWorld | AI: WorldIntelligence | Ticks: 60"),
        ];

        for (file, expected_substr) in cases {
            let path = examples_dir.join(file);
            let src = fs::read_to_string(&path).expect("read example file");
            let (_, exec) = compile_and_execute(&src, file, Some(examples_dir.clone()))
                .unwrap_or_else(|(_, d)| panic!("Failed compiling {}: {}", file, d));
            assert!(
                exec.stdout.contains(expected_substr),
                "File {} stdout '{}' did not contain '{}'",
                file,
                exec.stdout,
                expected_substr
            );
        }
    }

    #[test]
    fn test_multifile_import_resolution() {
        let manifest_dir = Path::new(env!("CARGO_MANIFEST_DIR"));
        let mf_dir = manifest_dir.join("../../examples/multifile");
        let main_path = mf_dir.join("main_project.obs");
        let src = fs::read_to_string(&main_path).expect("read main_project.obs");
        let (_, exec) = compile_and_execute(&src, "main_project.obs", Some(mf_dir))
            .expect("multifile compilation and execution should succeed");
        assert!(exec.stdout.contains("Layer output: 30"));
        assert!(exec.stdout.contains("Cube output: 27"));
    }

    #[test]
    fn test_negative_diagnostics_match_specification() {
        let manifest_dir = Path::new(env!("CARGO_MANIFEST_DIR"));
        let examples_dir = manifest_dir.join("../../examples");

        // 1. Static type mismatch
        let src_type = fs::read_to_string(examples_dir.join("err_type_mismatch.obs")).unwrap();
        let err_type = compile_source(&src_type, "err_type_mismatch.obs", None)
            .err()
            .expect("should reject type mismatch");
        assert_eq!(err_type.phase, diagnostics::DiagnosticPhase::Semantic);
        assert!(err_type.format_cli().contains("Type mismatch in declaration of 'age'"));

        // 2. Undefined variable
        let src_undef = fs::read_to_string(examples_dir.join("err_undefined_var.obs")).unwrap();
        let err_undef = compile_source(&src_undef, "err_undefined_var.obs", None)
            .err()
            .expect("should reject undefined variable");
        assert_eq!(err_undef.phase, diagnostics::DiagnosticPhase::Semantic);
        assert!(err_undef.format_cli().contains("Undefined identifier 'undeclared_variable'"));

        // 3. Invalid syntax
        let src_syn = fs::read_to_string(examples_dir.join("err_invalid_syntax.obs")).unwrap();
        let err_syn = compile_source(&src_syn, "err_invalid_syntax.obs", None)
            .err()
            .expect("should reject invalid syntax");
        assert_eq!(err_syn.phase, diagnostics::DiagnosticPhase::Parse);
        assert!(err_syn.format_cli().contains("Expected ')'"));

        // 4. Runtime division by zero
        let src_div = fs::read_to_string(examples_dir.join("err_runtime_div_zero.obs")).unwrap();
        let (_, err_div) = compile_and_execute(&src_div, "err_runtime_div_zero.obs", None)
            .err()
            .expect("should report runtime division by zero");
        assert_eq!(err_div.phase, diagnostics::DiagnosticPhase::Runtime);
        assert!(err_div.format_cli().contains("Division by zero"));
    }

    #[test]
    fn test_differential_vm_vs_native_x86_64_executable() {
        let manifest_dir = Path::new(env!("CARGO_MANIFEST_DIR"));
        let factorial_path = manifest_dir.join("../../examples/factorial.obs");
        let src = fs::read_to_string(&factorial_path).unwrap();

        // Path A: C++20 Bytecode/OBIR Virtual Machine
        let (bundle, vm_exec) = compile_and_execute(&src, "factorial.obs", None).unwrap();

        // Path B: Standalone Native x86-64 ELF Executable
        let out_bin = std::env::temp_dir().join("obs_test_factorial_native_bin");
        c_abi::compile_obir_to_native_executable(&bundle.obir.to_json(), "factorial.obs", &out_bin)
            .expect("Native x86-64 compilation succeeds");
        let native_out = Command::new(&out_bin)
            .output()
            .expect("Run compiled native binary");
        let _ = fs::remove_file(&out_bin);

        assert!(native_out.status.success());
        let native_stdout = String::from_utf8_lossy(&native_out.stdout).trim().to_string();
        assert_eq!(vm_exec.stdout.trim(), native_stdout);
        assert_eq!(native_stdout, "120");
    }
}
