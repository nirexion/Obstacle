# OBSTACLE Generation 2 — Technical Readiness Audit & Architecture Plan

**Status:** Pre-Implementation Technical Audit (Prepared after CI/CD & Workflow Stabilization)
**Current Baseline:** OBSTACLE Language Specification v1.0 (`obs-native` v1.0.0, C ABI `0x00010000`, `obstacle-lang` v0.1.0)
**Repository:** `https://github.com/nirexion/Obstacle`

---

## 1. Executive Summary

Following the audit and stabilization of `.github/workflows/ci.yml` and `.github/workflows/release.yml`, the OBSTACLE repository now enforces a 7-stage verification pipeline (Stages A–G) across Ubuntu Linux x64 and Windows x64 (`native-cross-platform-matrix`), gated release verification (`verify-and-package-release` -> `publish-github-release`), and zero-warning static analysis (`cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, CMake `-Wall -Wextra -Wpedantic` / MSVC `/W4`).

This document defines the technical audit and engineering design for **Generation 2** runtime evolution. Per the CI recovery directive, **no Generation 2 runtime features have been implemented in this branch**.

---

## 2. Current Baseline vs. Generation 2 Target Subsystems

| Subsystem | Generation 1 / v1.0 Baseline (`main` @ `286e81a` + CI Recovery) | Generation 2 Target Architecture |
| :--- | :--- | :--- |
| **1. `interface` & `implement` Dispatch** | Static compile-time method signature verification in `Obstacle/native/rust-compiler/src/semantic.rs` and direct `CALL` lowering in `src/obir.rs`. | Monomorphized static dispatch for concrete types + fat-pointer (`{ data_ptr, vtable_ptr }`) dynamic dispatch via `CALL_VTABLE` OBIR opcode in `Obstacle/native/cpp-runtime/src/vm.cpp`. |
| **2. Native CPU Tensor Runtime** | Contiguous `std::vector<double>` buffer inside `Value::tensor_data` (`vm.cpp`) supporting 1D/2D `TENSOR_NEW`, dot product, sum, and mean. | N-dimensional strided tensor arena (`ObsTensorBuffer`) with explicit shape/stride descriptors (`SmallVec<[usize; 6]>`), zero-copy slicing/transposition, and broadcast arithmetic. |
| **3. SIMD Acceleration** | Scalar `double` / `float` loops compiled with `-O2` auto-vectorization. | Explicit `Float32x4` / `Float32x8` SIMD kernels (x86-64 AVX2/FMA + SSE4.2 fallback; ARM64 NEON) gated by runtime CPUID / `std::is_x86_feature_detected!` dispatch table. |
| **4. Vulkan GPU Compute** | Declarative `rendering: vulkan` world/network metadata validated in semantic analysis and recorded in engine descriptors. | Optional Vulkan 1.2 compute backend (`VK_KHR_storage_buffer_storage_class`) with SPIR-V compute shaders for matmul/conv2d and automatic fallback to the SIMD CPU tensor engine on headless CI runners. |
| **5. Rust-to-C++ ABI Integration** | C ABI v1.0.0 (`OBS_ABI_VERSION_HEX = 0x00010000` in `Obstacle/native/include/obstacle_abi.h`) exchanging JSON-serialized OBIR payloads and execution results. | Versioned C ABI v2.0 (`0x00020000`) preserving v1.0 entry points while adding zero-copy binary OBIR buffers, direct tensor memory views (`ObsTensorView`), and vtable registration descriptors. |

---

## 3. Detailed Subsystem Audit & Implementation Blueprint

### 3.1 Real `interface` Dynamic Dispatch and Vtables
- **Current Code Locations**:
  - `Obstacle/native/rust-compiler/src/ast.rs`: `Stmt::InterfaceDecl`, `Stmt::ImplementDecl`
  - `Obstacle/native/rust-compiler/src/semantic.rs`: `interfaces` and `implementations` tables
  - `Obstacle/native/rust-compiler/src/obir.rs`: `OBIRModule` function lowering
- **Generation 2 Design**:
  1. Emit canonical method slot indices (`0..N`) per `interface` declaration during semantic analysis.
  2. Lower `implement InterfaceName for DataType` methods into mangled OBIR functions (`__impl_InterfaceName_for_DataType_method`) and emit an `OBIRVTableDef` table in the OBIR module header.
  3. Introduce OBIR instructions `BOX_INTERFACE <dst>, <value>, <vtable_id>` and `CALL_INTERFACE <dst>, <receiver>, <slot_idx>, <args...>`.

### 3.2 Native CPU Tensor Runtime & 3.3 Safe Runtime SIMD Detection
- **Current Code Locations**:
  - `Obstacle/native/cpp-runtime/include/obstacle_vm.hpp`
  - `Obstacle/native/cpp-runtime/src/vm.cpp`
- **Generation 2 Design**:
  1. Introduce `struct ObsTensor` in `obstacle_vm.hpp` storing `dtype` (`Float32`, `Float64`, `Int32`, `Int64`), `shape` (`std::vector<int64_t>`), `strides` (`std::vector<int64_t>`), and a 64-byte cache-line-aligned data buffer.
  2. Implement a runtime CPU capability dispatcher (`detect_cpu_simd_caps()`) using `__cpuid_count` (MSVC/GCC/Clang x86-64) so binaries remain portable across older x86-64 CPUs and GitHub Actions runners (`ubuntu-latest` and `windows-latest`) while using AVX2+FMA when supported.

### 3.4 Vulkan GPU Compute Backend with Headless Fallback
- **CI Compatibility Constraint**:
  - Standard GitHub Actions runners (`ubuntu-latest`, `windows-latest`) do not provide physical discrete GPUs.
  - Generation 2 must dynamically load `libvulkan.so.1` / `vulkan-1.dll` at runtime (or use Lavapipe software Vulkan on Linux) and cleanly fall back to the deterministic CPU SIMD tensor backend whenever no Vulkan compute queue is present.

### 3.5 Versioned Rust-to-C++ ABI Integration
- **Current Code Locations**:
  - `Obstacle/native/include/obstacle_abi.h`
  - `Obstacle/native/rust-compiler/src/c_abi.rs`
  - `Obstacle/native/cpp-runtime/tests/test_cpp_vm.cpp`
- **Generation 2 Design**:
  - Maintain backward compatibility for `obs_vm_abi_version()`, `obs_vm_create()`, `obs_vm_validate_obir()`, and `obs_vm_execute_obir()`.
  - Add CTest assertions in `test_cpp_vm.cpp` and Rust FFI tests in `src/lib.rs` verifying struct layout (`sizeof` / `alignof`) across Rust `#[repr(C)]` and C++20 `static_assert`.
