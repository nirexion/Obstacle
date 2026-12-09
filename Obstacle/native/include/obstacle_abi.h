/*
 * OBSTACLE Native Compiler & Runtime Stable C ABI Header (obstacle_abi.h)
 *
 * Defines the explicit, versioned C ABI boundary between:
 *   - Rust Compiler Frontend & OBIR Generator (Obstacle/native/rust-compiler)
 *   - C++20 OBIR Bytecode Virtual Machine & Game/AGI Runtime (Obstacle/native/cpp-runtime)
 *
 * Memory Ownership Rules:
 *   1. Strings passed as `const char*` into an ABI function are borrowed only for the
 *      duration of the call; the callee never frees caller-owned buffers.
 *   2. Any `char*` returned by `obs_compiler_free_string` or `obs_vm_*` accessors is owned
 *      by the producing subsystem until explicitly released or until `obs_vm_destroy` is called.
 *   3. No C++ exceptions or Rust panics ever cross the `extern "C"` boundary.
 */

#ifndef OBSTACLE_NATIVE_ABI_H
#define OBSTACLE_NATIVE_ABI_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ABI Version 1.0.0 (0x00010000) */
#define OBS_ABI_VERSION_MAJOR 1
#define OBS_ABI_VERSION_MINOR 0
#define OBS_ABI_VERSION_PATCH 0
#define OBS_ABI_VERSION       0x00010000U

/* Status & Error Codes */
typedef enum ObsStatusCode {
    OBS_STATUS_OK                  = 0,
    OBS_STATUS_LEX_ERROR           = 1,
    OBS_STATUS_PARSE_ERROR         = 2,
    OBS_STATUS_SEMANTIC_ERROR      = 3,
    OBS_STATUS_OBIR_VALIDATION_ERR = 4,
    OBS_STATUS_RUNTIME_ERROR       = 5,
    OBS_STATUS_STEP_LIMIT_EXCEEDED = 6,
    OBS_STATUS_ABI_INVALID_ARG     = 7
} ObsStatusCode;

/* Opaque C++ Virtual Machine Context */
typedef struct ObsVmContext ObsVmContext;

/* ============================================================================
 * C++ OBIR Virtual Machine & Native Runtime C ABI (Exported by libobstacle_vm)
 * ============================================================================ */

/**
 * Return the packed 32-bit ABI version implemented by the C++ runtime.
 */
uint32_t obs_vm_abi_version(void);

/**
 * Return a static null-terminated version string for the C++ OBIR VM.
 */
const char* obs_vm_version_string(void);

/**
 * Allocate a new isolated OBIR Virtual Machine instance.
 * Must be released by calling `obs_vm_destroy(ctx)`.
 */
ObsVmContext* obs_vm_create(void);

/**
 * Destroy an OBIR Virtual Machine instance and release all owned memory.
 */
void obs_vm_destroy(ObsVmContext* ctx);

/**
 * Validate an OBIR module payload (either full `.obir` file text or raw OBIR JSON)
 * without executing it.
 * Returns OBS_STATUS_OK (0) if valid, or OBS_STATUS_OBIR_VALIDATION_ERR on error.
 */
int32_t obs_vm_validate_obir(ObsVmContext* ctx, const char* obir_payload);

/**
 * Validate and execute an OBIR module payload (either `.obir` file text or OBIR JSON)
 * inside the C++ virtual machine.
 * Returns OBS_STATUS_OK (0) on success, or an ObsStatusCode on validation/runtime failure.
 */
int32_t obs_vm_execute_obir(ObsVmContext* ctx, const char* obir_payload, const char* source_filename);

/**
 * Borrow the captured standard output string from the last execution on `ctx`.
 * Pointer remains valid until the next execution or `obs_vm_destroy(ctx)`.
 */
const char* obs_vm_get_stdout(const ObsVmContext* ctx);

/**
 * Borrow the structured JSON execution report (stdout, step_count, globals, engine_state)
 * from the last execution on `ctx`.
 */
const char* obs_vm_get_execution_json(const ObsVmContext* ctx);

/**
 * Borrow the formatted diagnostic error string (`[OBIRError]` or `[RuntimeError]`)
 * if the last operation returned a non-zero status code.
 */
const char* obs_vm_get_last_error(const ObsVmContext* ctx);

/**
 * Return the deterministic instruction step count executed during the last run.
 */
uint64_t obs_vm_get_step_count(const ObsVmContext* ctx);

#ifdef __cplusplus
}
#endif

#endif /* OBSTACLE_NATIVE_ABI_H */
