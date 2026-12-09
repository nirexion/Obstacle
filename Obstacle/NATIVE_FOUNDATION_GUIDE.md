# OBSTACLE — Generation 1: Native Language Foundation (`NATIVE_FOUNDATION_GUIDE.md`)

**Official Language Name**: OBSTACLE (`.obs`)  
**Intermediate Representation**: OBIR (`.obir`)  
**Native Compiler Frontend**: Rust 2021 (`Obstacle/native/rust-compiler`)  
**Native Runtime & Virtual Machine**: C++20 (`Obstacle/native/cpp-runtime`)  
**Compiler / Runtime Boundary**: Stable C ABI (`Obstacle/native/include/obstacle_abi.h`, `OBS_ABI_VERSION = 0x00010000`)

---

## 1. Repository Audit & Migration Inventory

To eliminate Python as a required compiler/runtime dependency while preserving 100% backward compatibility with all existing `.obs` programs and `.obir` artifacts, the repository has been audited and migrated into a native **Rust + C++20** foundation alongside the preserved Python reference implementation:

| Subsystem | Legacy Reference (`Python 3.11`) | Native Implementation (`Rust` / `C++20`) | Status | Verification Suite |
| :--- | :--- | :--- | :--- | :--- |
| **Lexer & Indentation Stack** | `Obstacle/compiler/lexer/lexer.py` | `Obstacle/native/rust-compiler/src/lexer.rs` (Rust) | **Implemented & Tested** | `cargo test` (`test_native_lexer_indentation_and_arrows`) |
| **Recursive-Descent Parser & AST** | `Obstacle/compiler/parser/parser.py` | `Obstacle/native/rust-compiler/src/parser.rs`, `src/ast.rs` (Rust) | **Implemented & Tested** | `cargo test` (`test_compile_and_execute_existing_obstacle_examples`) |
| **Static Semantic Analyzer & Type Checker** | `Obstacle/compiler/semantic/analyzer.py` | `Obstacle/native/rust-compiler/src/semantic.rs` (Rust) | **Implemented & Tested** | `cargo test` (`test_negative_diagnostics_match_specification`) |
| **Multi-File Module Resolver** | `Obstacle/compiler/modules/resolver.py` | `Obstacle/native/rust-compiler/src/semantic.rs` (Rust) | **Implemented & Tested** | `cargo test` (`test_multifile_import_resolution`) |
| **Typed OBIR Generator & Serializer** | `Obstacle/compiler/ir/obir.py` | `Obstacle/native/rust-compiler/src/obir.rs` (Rust) | **Implemented & Tested** | `cargo test` + `ctest` |
| **Canonical 4-Space Formatter** | `Obstacle/compiler/formatter/formatter.py` | `Obstacle/native/rust-compiler/src/formatter.rs` (Rust) | **Implemented & Tested** | `obs-native fmt --check` |
| **Stable C ABI Boundary** | N/A (In-process Python) | `Obstacle/native/include/obstacle_abi.h`, `src/c_abi.rs` | **Implemented & Tested** | `test_cpp_vm` + `test_c_abi_version_and_handshake` |
| **OBIR Bytecode Virtual Machine (Path A)** | `Obstacle/runtime/interpreter.py` | `Obstacle/native/cpp-runtime/src/vm.cpp` (C++20) | **Implemented & Tested** | `ctest` (`cpp_vm_and_abi_suite`) |
| **Native x86-64 Executable Backend (Path B)** | N/A | `Obstacle/native/rust-compiler/src/c_abi.rs` (`obs-native build --native`) | **Implemented & Tested** | `cargo test` (`test_differential_vm_vs_native_x86_64_executable`) |
| **AGI Sandbox & Deterministic ECS Engine** | `Obstacle/runtime/engine.py` | `Obstacle/native/cpp-runtime/src/vm.cpp` (C++20) | **Implemented & Tested** | `test_cpp_vm` + `agi_world_simulation.obs` |
| **Standalone CLI Driver (`obs-native`)** | `Obstacle/cli/obs.py` | `Obstacle/native/rust-compiler/src/main.rs` (Rust) | **Implemented & Tested** | 17/17 E2E CLI checks |
| **Desktop IDE (Qt 6 C++)** | Web Workbench (`src/App.tsx`) | Planned for Generation 3 (`Obstacle/studio/desktop`) | **Planned** | Requires Qt 6 SDK |
| **Android Mobile Studio (Kotlin/NDK/JNI)** | N/A | Planned for Generation 4 (`Obstacle/mobile/android`) | **Planned** | Requires Android SDK & NDK r26+ |
| **Self-Hosted Compiler in `.obs`** | N/A | Planned for Generation 8 | **Planned** | Bootstrap equivalence gate |

---

## 2. Technology Ownership & Stable C ABI (`obstacle_abi.h`)

### 2.1 Rust Ownership (`Obstacle/native/rust-compiler/`)
- **Lexical Analysis (`src/lexer.rs`)**: 4-space indentation stack (`INDENT`, `DEDENT`, `NEWLINE`), bracket/brace newline suppression, and full token location tracking.
- **Syntax Parsing & AST (`src/parser.rs`, `src/ast.rs`)**: Parses `module`, `import`, `fn`, `let`/`mut`, `if`/`elif`/`else`, `for`/`while`, `type`/`struct`/`model`, and Generation 1 `world`/`agent`/`npc` declarations (both `{ ... }` and `:` indented syntax).
- **Static Type Checking & AGI Sandbox Rules (`src/semantic.rs`)**: Enforces static types, mutability (`let` vs `mut`), multi-file module resolution, and compile-time rejection of unsafe AGI control modes (`unrestricted_os`).
- **Typed OBIR Generation (`src/obir.rs`)**: Lowers validated AST into canonical OBIR v0.1.0/v0.2.0 instruction streams.
- **Zero-Network Offline Build**: Uses Rust `std` exclusively with zero external `crates.io` dependencies, guaranteeing 100% offline compilation.

### 2.2 C++20 Ownership (`Obstacle/native/cpp-runtime/`)
- **OBIR Bytecode Virtual Machine (`src/vm.cpp`)**: Validates all 6 OBIR schema invariants before execution and executes 40 register-based opcodes with deterministic step budgets (`MAX_STEPS = 200,000`) and call-depth protection (`MAX_CALL_DEPTH = 128`).
- **Native Tensor, ECS, Scene & AGI Runtime**: Implements 1D/2D Tensor operations (`@` matrix product), 3D math (`Vec2`, `Vec3`, `Quat`), deterministic 60Hz ECS physics integration with 32-bit FNV-1a checksums, glTF 2.0 scene nodes, and sandboxed AGI agent tool execution with permission audit logs.

### 2.3 Stable C ABI Contract (`Obstacle/native/include/obstacle_abi.h`)
- Version constant: `OBS_ABI_VERSION = 0x00010000U` (v1.0.0).
- Explicit lifecycle functions: `obs_vm_create()`, `obs_vm_validate_obir()`, `obs_vm_execute_obir()`, `obs_vm_get_stdout()`, `obs_vm_get_execution_json()`, `obs_vm_get_last_error()`, `obs_vm_destroy()`.
- No C++ exceptions or Rust panics cross the `extern "C"` boundary; all strings passed into the ABI are borrowed for the call duration, and returned buffers are owned by `ObsVmContext` until `obs_vm_destroy()`.

---

## 3. Building and Testing on Linux x64 and Windows x64

### 3.1 Linux x64 (GCC / Clang + CMake + Cargo)

```bash
# 1. Build and test the C++20 OBIR Virtual Machine & C ABI library
cmake -S Obstacle/native/cpp-runtime -B Obstacle/native/cpp-runtime/build
cmake --build Obstacle/native/cpp-runtime/build
ctest --test-dir Obstacle/native/cpp-runtime/build --output-on-failure -V

# 2. Build and test the Rust Compiler Workspace (links against libobstacle_vm.a)
cargo test --manifest-path Obstacle/native/rust-compiler/Cargo.toml
cargo build --release --manifest-path Obstacle/native/rust-compiler/Cargo.toml

# 3. Execute .obs programs via the standalone native binary (Zero Python required)
./Obstacle/native/rust-compiler/target/release/obs-native --version
./Obstacle/native/rust-compiler/target/release/obs-native run Obstacle/examples/hello.obs
./Obstacle/native/rust-compiler/target/release/obs-native run Obstacle/examples/agi_world_simulation.obs

# 4. Path B: Compile .obs directly to a standalone native x86-64 executable binary
./Obstacle/native/rust-compiler/target/release/obs-native build Obstacle/examples/factorial.obs --native -o /tmp/factorial_bin
/tmp/factorial_bin
```

### 3.2 Windows x64 (MSVC / Visual Studio 2022 + CMake + Cargo)

```powershell
# 1. Configure and build the C++20 runtime with CMake
cmake -S Obstacle/native/cpp-runtime -B Obstacle/native/cpp-runtime/build -DCMAKE_BUILD_TYPE=Release
cmake --build Obstacle/native/cpp-runtime/build --config Release
ctest --test-dir Obstacle/native/cpp-runtime/build -C Release --output-on-failure

# 2. Build and test the Rust compiler workspace
cargo test --manifest-path Obstacle/native/rust-compiler/Cargo.toml
cargo build --release --manifest-path Obstacle/native/rust-compiler/Cargo.toml

# 3. Run OBSTACLE programs natively
.\Obstacle\native\rust-compiler\target\release\obs-native.exe run Obstacle\examples\hello.obs
```
