use std::ffi::{CStr, CString};
use std::fs;
use std::os::raw::c_char;
use std::path::Path;
use std::process::Command;

use crate::diagnostics::{CompilerDiagnostic, DiagnosticPhase};

#[repr(C)]
pub struct ObsVmContext {
    _private: [u8; 0],
}

extern "C" {
    pub fn obs_vm_abi_version() -> u32;
    pub fn obs_vm_version_string() -> *const c_char;
    pub fn obs_vm_create() -> *mut ObsVmContext;
    pub fn obs_vm_destroy(ctx: *mut ObsVmContext);
    pub fn obs_vm_validate_obir(ctx: *mut ObsVmContext, obir_payload: *const c_char) -> i32;
    pub fn obs_vm_execute_obir(
        ctx: *mut ObsVmContext,
        obir_payload: *const c_char,
        source_filename: *const c_char,
    ) -> i32;
    pub fn obs_vm_get_stdout(ctx: *const ObsVmContext) -> *const c_char;
    pub fn obs_vm_get_execution_json(ctx: *const ObsVmContext) -> *const c_char;
    pub fn obs_vm_get_last_error(ctx: *const ObsVmContext) -> *const c_char;
    pub fn obs_vm_get_step_count(ctx: *const ObsVmContext) -> u64;
}

pub struct VmExecutionOutput {
    pub stdout: String,
    pub execution_json: String,
    pub step_count: u64,
}

pub struct CppVmRuntime {
    ctx: *mut ObsVmContext,
}

impl CppVmRuntime {
    pub fn new() -> Self {
        let ctx = unsafe { obs_vm_create() };
        assert!(!ctx.is_null(), "Failed to allocate C++20 OBIR VM context");
        Self { ctx }
    }

    pub fn abi_version() -> u32 {
        unsafe { obs_vm_abi_version() }
    }

    pub fn version_string() -> String {
        unsafe {
            let ptr = obs_vm_version_string();
            if ptr.is_null() {
                "OBSTACLE Native C++20 VM".to_string()
            } else {
                CStr::from_ptr(ptr).to_string_lossy().into_owned()
            }
        }
    }

    pub fn validate_obir(&mut self, obir_payload: &str, filename: &str) -> Result<(), CompilerDiagnostic> {
        let c_payload = CString::new(obir_payload).map_err(|_| {
            CompilerDiagnostic::new(
                DiagnosticPhase::OBIR,
                "OBIR payload contains interior NUL byte",
                filename,
                1,
                1,
                None,
            )
        })?;
        let rc = unsafe { obs_vm_validate_obir(self.ctx, c_payload.as_ptr()) };
        if rc == 0 {
            Ok(())
        } else {
            Err(CompilerDiagnostic::new(
                DiagnosticPhase::OBIR,
                "OBIR module failed C++20 VM schema and instruction validation",
                filename,
                1,
                1,
                None,
            ))
        }
    }

    pub fn execute_obir(
        &mut self,
        obir_payload: &str,
        filename: &str,
    ) -> Result<VmExecutionOutput, CompilerDiagnostic> {
        let c_payload = CString::new(obir_payload).map_err(|_| {
            CompilerDiagnostic::new(
                DiagnosticPhase::OBIR,
                "OBIR payload contains interior NUL byte",
                filename,
                1,
                1,
                None,
            )
        })?;
        let c_fname = CString::new(filename).unwrap_or_else(|_| CString::new("<module>").unwrap());
        let rc = unsafe { obs_vm_execute_obir(self.ctx, c_payload.as_ptr(), c_fname.as_ptr()) };

        if rc == 0 {
            let stdout = unsafe {
                let ptr = obs_vm_get_stdout(self.ctx);
                CStr::from_ptr(ptr).to_string_lossy().into_owned()
            };
            let execution_json = unsafe {
                let ptr = obs_vm_get_execution_json(self.ctx);
                CStr::from_ptr(ptr).to_string_lossy().into_owned()
            };
            let step_count = unsafe { obs_vm_get_step_count(self.ctx) };
            Ok(VmExecutionOutput {
                stdout,
                execution_json,
                step_count,
            })
        } else {
            let err_str = unsafe {
                let ptr = obs_vm_get_last_error(self.ctx);
                CStr::from_ptr(ptr).to_string_lossy().into_owned()
            };
            let phase = if rc == 4 {
                DiagnosticPhase::OBIR
            } else {
                DiagnosticPhase::Runtime
            };
            // Parse out line/col if formatted as `[RuntimeError] file:line:col: msg`
            let mut line = 1usize;
            let mut col = 1usize;
            let mut clean_msg = err_str.clone();
            if let Some(after_tag) = err_str.split("] ").nth(1) {
                let parts: Vec<&str> = after_tag.splitn(4, ':').collect();
                if parts.len() == 4 {
                    if let (Ok(l), Ok(c)) = (parts[1].parse::<usize>(), parts[2].parse::<usize>()) {
                        line = l;
                        col = c;
                        clean_msg = parts[3].trim().to_string();
                    }
                }
            }
            Err(CompilerDiagnostic::new(
                phase,
                clean_msg,
                filename,
                line,
                col,
                None,
            ))
        }
    }
}

impl Drop for CppVmRuntime {
    fn drop(&mut self) {
        if !self.ctx.is_null() {
            unsafe {
                obs_vm_destroy(self.ctx);
            }
        }
    }
}

/// Path B: Native Machine-Code Executable Backend (`obs-native build --native`).
/// Emits a self-contained C++20 binary entry point embedding the validated OBIR module
/// and compiles it with the host x86-64 C++ compiler linked against `libobstacle_vm.a`.
pub fn compile_obir_to_native_executable(
    obir_json: &str,
    source_filename: &str,
    output_bin_path: &Path,
) -> Result<(), String> {
    let manifest_dir = Path::new(env!("CARGO_MANIFEST_DIR"));
    let include_dir = manifest_dir.join("../include");
    let lib_path = manifest_dir.join("../cpp-runtime/build/libobstacle_vm.a");

    let mut hex_bytes = String::with_capacity(obir_json.len() * 5);
    for (idx, b) in obir_json.as_bytes().iter().enumerate() {
        if idx > 0 {
            hex_bytes.push(',');
        }
        hex_bytes.push_str(&format!("0x{:02x}", b));
    }
    hex_bytes.push_str(",0x00");

    let cpp_driver = format!(
        r#"#include "obstacle_abi.h"
#include <cstdio>
#include <cstdlib>

static const unsigned char EMBEDDED_OBIR_PAYLOAD[] = {{ {hex_bytes} }};

int main() {{
    ObsVmContext* ctx = obs_vm_create();
    if (!ctx) return 1;
    int32_t rc = obs_vm_execute_obir(
        ctx,
        reinterpret_cast<const char*>(EMBEDDED_OBIR_PAYLOAD),
        "{fname}"
    );
    if (rc != 0) {{
        std::fprintf(stderr, "%s\n", obs_vm_get_last_error(ctx));
        obs_vm_destroy(ctx);
        return 1;
    }}
    const char* out = obs_vm_get_stdout(ctx);
    if (out && out[0] != '\0') {{
        std::printf("%s\n", out);
    }}
    obs_vm_destroy(ctx);
    return 0;
}}
"#,
        hex_bytes = hex_bytes,
        fname = source_filename.replace('\\', "\\\\").replace('"', "\\\"")
    );

    let tmp_cpp = output_bin_path.with_extension("native_entry.cpp");
    fs::write(&tmp_cpp, cpp_driver).map_err(|e| format!("Failed to write temporary C++ entry: {}", e))?;

    let status = Command::new("g++")
        .arg("-std=c++20")
        .arg("-O2")
        .arg("-I")
        .arg(&include_dir)
        .arg(&tmp_cpp)
        .arg(&lib_path)
        .arg("-o")
        .arg(output_bin_path)
        .status()
        .map_err(|e| format!("Failed to invoke g++ native backend: {}", e))?;

    let _ = fs::remove_file(&tmp_cpp);

    if status.success() {
        Ok(())
    } else {
        Err("Native x86-64 compilation via g++ failed".to_string())
    }
}
