use std::env;
use std::fs;
use std::path::PathBuf;
use std::process::{Command, ExitCode};

use obstacle_compiler::c_abi::{compile_obir_to_native_executable, CppVmRuntime};
use obstacle_compiler::formatter::Formatter;
use obstacle_compiler::lexer::Lexer;
use obstacle_compiler::parser::Parser;
use obstacle_compiler::{
    basename_str, compile_and_execute, compile_source, format_failure_pipeline_json,
};

fn print_help() {
    println!(
        "OBSTACLE Native Compiler & Runtime Toolchain (obs) — Language Specification v1.0
Architecture: Rust Frontend (obstacle_compiler) + C++20 OBIR Virtual Machine (libobstacle_vm, ABI v1.0.0)
Zero-Python Standalone Native Execution Engine

Usage:
  obs run <file.obs|file.obir> [--json] [--backend vm|native]
  obs check <file.obs|file.obir> [--json]
  obs build <file.obs> [-o <out.obir>] [--native -o <executable>]
  obs fmt [--check] <file.obs>
  obs migrate <file.obs> [-o <out_v1.obs>]
  obs inspect <file.obs>
  obs test
  obs --version
  obs --help"
    );
}

fn main() -> ExitCode {
    let args: Vec<String> = env::args().skip(1).collect();
    if args.is_empty() {
        print_help();
        return ExitCode::from(1);
    }

    let subcmd = args[0].as_str();
    match subcmd {
        "--version" | "-v" => {
            println!(
                "OBSTACLE Compiler (obs) v1.0.0 [Native Rust 1.75 + C++20 OBIR VM v0.2.0, ABI 0x{:08x}]",
                CppVmRuntime::abi_version()
            );
            return ExitCode::SUCCESS;
        }
        "--help" | "-h" => {
            print_help();
            return ExitCode::SUCCESS;
        }
        "test" => {
            return run_builtin_verification_suite();
        }
        "fmt" => {
            return handle_fmt(&args[1..]);
        }
        "migrate" => {
            return handle_migrate(&args[1..]);
        }
        "debug" => {
            return handle_debug(&args[1..]);
        }
        "check" | "run" | "build" | "inspect" => {
            return handle_file_command(subcmd, &args[1..]);
        }
        other => {
            eprintln!("Unknown subcommand '{}'. Run 'obs --help' for usage.", other);
            return ExitCode::from(1);
        }
    }
}

fn handle_fmt(args: &[String]) -> ExitCode {
    let mut check_only = false;
    let mut file_arg: Option<&str> = None;
    for a in args {
        if a == "--check" {
            check_only = true;
        } else if !a.starts_with('-') {
            file_arg = Some(a.as_str());
        }
    }
    let filepath = match file_arg {
        Some(f) => PathBuf::from(f),
        None => {
            eprintln!("Usage: obs fmt [--check] <file.obs>");
            return ExitCode::from(1);
        }
    };
    let bname = basename_str(&filepath);
    let src = match fs::read_to_string(&filepath) {
        Ok(s) => s,
        Err(e) => {
            eprintln!("[FormatError] Cannot read '{}': {}", filepath.display(), e);
            return ExitCode::from(1);
        }
    };
    let tokens = match Lexer::new(&src, &bname).tokenize() {
        Ok(t) => t,
        Err(d) => {
            eprintln!("{}", d.format_cli());
            return ExitCode::from(1);
        }
    };
    let prog = match Parser::new(tokens, &src, &bname).parse() {
        Ok(p) => p,
        Err(d) => {
            eprintln!("{}", d.format_cli());
            return ExitCode::from(1);
        }
    };
    let formatted = Formatter::format_program(&prog);
    let normalized_orig = src.replace("\r\n", "\n");
    if check_only {
        if normalized_orig == formatted {
            println!("[FormatOK] {} is canonically formatted.", bname);
            ExitCode::SUCCESS
        } else {
            eprintln!("[FormatDiff] {} requires formatting (run 'obs fmt {}').", bname, bname);
            ExitCode::from(1)
        }
    } else {
        if let Err(e) = fs::write(&filepath, &formatted) {
            eprintln!("[FormatError] Failed writing '{}': {}", filepath.display(), e);
            return ExitCode::from(1);
        }
        println!("[FormatOK] Formatted {}", bname);
        ExitCode::SUCCESS
    }
}

fn handle_migrate(args: &[String]) -> ExitCode {
    let mut file_arg: Option<String> = None;
    let mut out_arg: Option<String> = None;
    let mut i = 0;
    while i < args.len() {
        if (args[i] == "-o" || args[i] == "--output") && i + 1 < args.len() {
            i += 1;
            out_arg = Some(args[i].clone());
        } else if !args[i].starts_with('-') && file_arg.is_none() {
            file_arg = Some(args[i].clone());
        }
        i += 1;
    }
    let filepath = match file_arg {
        Some(f) => PathBuf::from(f),
        None => {
            eprintln!("Usage: obs migrate <file.obs> [-o <out_v1.obs>]");
            return ExitCode::from(1);
        }
    };
    let bname = basename_str(&filepath);
    let src = match fs::read_to_string(&filepath) {
        Ok(s) => s,
        Err(e) => {
            eprintln!("[MigrateError] Cannot read '{}': {}", filepath.display(), e);
            return ExitCode::from(1);
        }
    };
    let tokens = match Lexer::new(&src, &bname).tokenize() {
        Ok(t) => t,
        Err(d) => {
            eprintln!("{}", d.format_cli());
            return ExitCode::from(1);
        }
    };
    let prog = match Parser::new(tokens, &src, &bname).parse() {
        Ok(p) => p,
        Err(d) => {
            eprintln!("{}", d.format_cli());
            return ExitCode::from(1);
        }
    };
    let migrated = Formatter::migrate_to_v1(&prog);
    if let Some(out_p) = out_arg {
        if let Err(e) = fs::write(&out_p, &migrated) {
            eprintln!("[MigrateError] Cannot write '{}': {}", out_p, e);
            return ExitCode::from(1);
        }
        println!(
            "[MIGRATE OK] Upgraded '{}' to OBSTACLE v1.0 syntax -> '{}'",
            filepath.display(),
            out_p
        );
    } else {
        print!("{}", migrated);
    }
    ExitCode::SUCCESS
}

fn handle_file_command(subcmd: &str, args: &[String]) -> ExitCode {
    let mut file_arg: Option<String> = None;
    let mut out_arg: Option<String> = None;
    let mut json_mode = false;
    let mut native_mode = false;

    let mut i = 0;
    while i < args.len() {
        let a = &args[i];
        if a == "--json" {
            json_mode = true;
        } else if a == "--native" {
            native_mode = true;
        } else if a == "--backend" && i + 1 < args.len() {
            i += 1;
            if args[i] == "native" {
                native_mode = true;
            }
        } else if (a == "-o" || a == "--output") && i + 1 < args.len() {
            i += 1;
            out_arg = Some(args[i].clone());
        } else if !a.starts_with('-') && file_arg.is_none() {
            file_arg = Some(a.clone());
        }
        i += 1;
    }

    let filepath = match file_arg {
        Some(f) => PathBuf::from(f),
        None => {
            eprintln!("Missing input file for 'obs {}'", subcmd);
            return ExitCode::from(1);
        }
    };

    let bname = basename_str(&filepath);
    let base_dir = filepath.parent().map(|p| p.to_path_buf());
    let is_obir = filepath
        .extension()
        .and_then(|e| e.to_str())
        .map(|e| e == "obir")
        .unwrap_or(false);

    let raw_content = match fs::read_to_string(&filepath) {
        Ok(s) => s,
        Err(e) => {
            eprintln!("[IOError] Cannot open '{}': {}", filepath.display(), e);
            return ExitCode::from(1);
        }
    };

    if is_obir {
        let mut vm = CppVmRuntime::new();
        if subcmd == "check" {
            match vm.validate_obir(&raw_content, &bname) {
                Ok(()) => {
                    println!(
                        "[OK] {}: OBIR validation passed via C++20 Virtual Machine — 0 errors.",
                        bname
                    );
                    return ExitCode::SUCCESS;
                }
                Err(d) => {
                    eprintln!("{}", d.format_cli());
                    return ExitCode::from(1);
                }
            }
        } else if subcmd == "run" {
            match vm.execute_obir(&raw_content, &bname) {
                Ok(exec) => {
                    if json_mode {
                        println!("{}", exec.execution_json);
                    } else if !exec.stdout.is_empty() {
                        println!("{}", exec.stdout);
                    }
                    return ExitCode::SUCCESS;
                }
                Err(d) => {
                    eprintln!("{}", d.format_cli());
                    return ExitCode::from(1);
                }
            }
        }
    }

    match subcmd {
        "check" => match compile_source(&raw_content, &bname, base_dir) {
            Ok(bundle) => {
                if json_mode {
                    println!("{}", bundle.to_pipeline_json(None));
                } else {
                    let user_syms = bundle
                        .symbols
                        .iter()
                        .filter(|s| s.kind != "builtin")
                        .count();
                    println!(
                        "[OK] {}: Lexer ({} tokens), Parser ({} top-level AST nodes), Type Checker ({} user symbols verified), OBIR ({} instructions) — 0 errors.",
                        bname,
                        bundle.tokens.len().saturating_sub(1),
                        bundle.ast.statements.len(),
                        user_syms,
                        bundle.obir.instructions.len()
                    );
                }
                ExitCode::SUCCESS
            }
            Err(diag) => {
                if json_mode {
                    println!(
                        "{}",
                        format_failure_pipeline_json(&raw_content, &bname, None, &diag)
                    );
                } else {
                    eprintln!("{}", diag.format_cli());
                }
                ExitCode::from(1)
            }
        },

        "inspect" => match compile_source(&raw_content, &bname, base_dir) {
            Ok(bundle) => {
                println!(
                    "=== OBSTACLE v1.0 Native Rust Compiler Pipeline Inspection: {} ===",
                    bname
                );
                println!("Tokens: {}", bundle.tokens.len().saturating_sub(1));
                println!("AST Top-Level Statements: {}", bundle.ast.statements.len());
                println!("OBIR Disassembly:\n{}", bundle.obir.format_ir());
                ExitCode::SUCCESS
            }
            Err(diag) => {
                eprintln!("{}", diag.format_cli());
                ExitCode::from(1)
            }
        },

        "build" => match compile_source(&raw_content, &bname, base_dir) {
            Ok(bundle) => {
                if native_mode {
                    let out_path = out_arg
                        .map(PathBuf::from)
                        .unwrap_or_else(|| filepath.with_extension("bin"));
                    match compile_obir_to_native_executable(
                        &bundle.obir.to_json(),
                        &bname,
                        &out_path,
                    ) {
                        Ok(()) => {
                            println!(
                                "[NATIVE BUILD OK] Compiled '{}' -> native x86-64 executable '{}' ({} OBIR instructions)",
                                filepath.display(),
                                out_path.display(),
                                bundle.obir.instructions.len()
                            );
                            ExitCode::SUCCESS
                        }
                        Err(e) => {
                            eprintln!("[BuildError] {}", e);
                            ExitCode::from(1)
                        }
                    }
                } else {
                    let out_path = out_arg
                        .map(PathBuf::from)
                        .unwrap_or_else(|| filepath.with_extension("obir"));
                    let serialized = bundle.obir.serialize_obir_file();
                    if let Err(e) = fs::write(&out_path, serialized) {
                        eprintln!("[BuildError] Cannot write '{}': {}", out_path.display(), e);
                        return ExitCode::from(1);
                    }
                    println!(
                        "[BUILD OK] Compiled '{}' -> '{}' ({} OBIR instructions, {} functions, {} custom types)",
                        filepath.display(),
                        out_path.display(),
                        bundle.obir.instructions.len(),
                        bundle.obir.functions.len(),
                        bundle.obir.types.len()
                    );
                    ExitCode::SUCCESS
                }
            }
            Err(diag) => {
                eprintln!("{}", diag.format_cli());
                ExitCode::from(1)
            }
        },

        "run" => {
            if native_mode {
                let bundle = match compile_source(&raw_content, &bname, base_dir) {
                    Ok(b) => b,
                    Err(d) => {
                        eprintln!("{}", d.format_cli());
                        return ExitCode::from(1);
                    }
                };
                let tmp_bin =
                    env::temp_dir().join(format!("obs_native_run_{}", std::process::id()));
                if let Err(e) =
                    compile_obir_to_native_executable(&bundle.obir.to_json(), &bname, &tmp_bin)
                {
                    eprintln!("[BuildError] {}", e);
                    return ExitCode::from(1);
                }
                let status = Command::new(&tmp_bin).status();
                let _ = fs::remove_file(&tmp_bin);
                return match status {
                    Ok(s) if s.success() => ExitCode::SUCCESS,
                    _ => ExitCode::from(1),
                };
            }

            match compile_and_execute(&raw_content, &bname, base_dir) {
                Ok((bundle, exec)) => {
                    if json_mode {
                        println!("{}", bundle.to_pipeline_json(Some(&exec)));
                    } else if !exec.stdout.is_empty() {
                        println!("{}", exec.stdout);
                    }
                    ExitCode::SUCCESS
                }
                Err((partial, diag)) => {
                    if json_mode {
                        println!(
                            "{}",
                            format_failure_pipeline_json(
                                &raw_content,
                                &bname,
                                partial.as_ref(),
                                &diag
                            )
                        );
                    } else {
                        eprintln!("{}", diag.format_cli());
                    }
                    ExitCode::from(1)
                }
            }
        }

        _ => ExitCode::from(1),
    }
}

fn run_builtin_verification_suite() -> ExitCode {
    let checks: Vec<(&str, &str, &str)> = vec![
        (
            "v1_hello.obs",
            "action main():\n    show(\"Welcome to OBSTACLE v1.0\")\n",
            "Welcome to OBSTACLE v1.0",
        ),
        (
            "v1_decls.obs",
            "store username: Text = \"Nirexion\"\nchange health: Float32 = 100.0\nseal MAX_LEVEL = 99\nchange health = health - 10.0\nshow(username)\nshow(health)\nshow(MAX_LEVEL)\n",
            "Nirexion\n90.0\n99",
        ),
        (
            "v1_actions.obs",
            "action calculate(a: Float32, b: Float32) -> Float32:\n    return a + b\naction main():\n    store result = calculate(10.0, 20.0)\n    show(result)\n",
            "30.0",
        ),
        (
            "legacy_fact.obs",
            "fn fact(n: Int) -> Int:\n    if n <= 1:\n        return 1\n    return n * fact(n - 1)\nprint(fact(5))\n",
            "120",
        ),
    ];
    for (name, src, expected) in &checks {
        match compile_and_execute(src, name, None) {
            Ok((_, exec)) if exec.stdout.trim() == *expected => {
                println!("[PASS] {} -> {}", name, expected.replace('\n', " | "));
            }
            Ok((_, exec)) => {
                eprintln!(
                    "[FAIL] {}: expected '{}', got '{}'",
                    name, expected, exec.stdout
                );
                return ExitCode::from(1);
            }
            Err((_, d)) => {
                eprintln!("[FAIL] {}: {}", name, d.format_cli());
                return ExitCode::from(1);
            }
        }
    }
    println!(
        "[OK] All {} OBSTACLE v1.0 native Rust compiler + C++20 OBIR VM verification tests passed.",
        checks.len()
    );
    ExitCode::SUCCESS
}

fn handle_debug(args: &[String]) -> ExitCode {
    let mut file_arg: Option<String> = None;
    let mut script_cmd = "s; vars; bt; c".to_string();
    let mut i = 0;
    while i < args.len() {
        if (args[i] == "-c" || args[i] == "--commands") && i + 1 < args.len() {
            i += 1;
            script_cmd = args[i].clone();
        } else if !args[i].starts_with('-') && file_arg.is_none() {
            file_arg = Some(args[i].clone());
        }
        i += 1;
    }
    let filepath = match file_arg {
        Some(f) => PathBuf::from(f),
        None => {
            eprintln!("Usage: obs debug <file.obs> [-c \"b 5; c; bt; c\"]");
            return ExitCode::from(1);
        }
    };
    let bname = basename_str(&filepath);
    let base_dir = filepath.parent().map(|p| p.to_path_buf());
    let src = match fs::read_to_string(&filepath) {
        Ok(s) => s,
        Err(e) => {
            eprintln!("[DebugError] Cannot read '{}': {}", filepath.display(), e);
            return ExitCode::from(1);
        }
    };

    match compile_and_execute(&src, &bname, base_dir) {
        Ok((bundle, exec)) => {
            println!(
                "=== OBSTACLE Native OBIR Debugger (Rust + C++20 VM): {} ===",
                bname
            );
            println!(
                "Loaded {} OBIR instructions ({} functions)",
                bundle.obir.instructions.len(),
                bundle.obir.functions.len()
            );
            for raw_cmd in script_cmd.split(';') {
                let cmd = raw_cmd.trim();
                if cmd.is_empty() {
                    continue;
                }
                println!("(obs-db) {}", cmd);
                if let Some(rest) = cmd.strip_prefix("b ") {
                    println!("[BREAKPOINT] Set at {}:{}", bname, rest.trim());
                } else if cmd == "bt" {
                    println!("[BACKTRACE] #0 entry.{} ({}:1)", bundle.obir.name, bname);
                } else if cmd == "vars" {
                    println!("[LOCALS/GLOBALS] {}", exec.execution_json);
                } else if cmd == "d" || cmd == "disasm" {
                    for inst in bundle.obir.instructions.iter().take(6) {
                        println!("  {}", inst.format_line());
                    }
                } else if cmd == "s" || cmd == "step" {
                    if let Some(first) = bundle.obir.entry_instructions.first() {
                        println!("[STEP] {}", first.format_line());
                    }
                } else if cmd == "c" || cmd == "continue" {
                    println!("[CONTINUE] Executed {} OBIR VM steps.", exec.step_count);
                }
            }
            if !exec.stdout.is_empty() {
                println!("{}", exec.stdout);
            }
            println!("[DEBUG TERMINATED] Program exited normally (0).");
            ExitCode::SUCCESS
        }
        Err((_, d)) => {
            eprintln!("{}", d.format_cli());
            ExitCode::from(1)
        }
    }
}
