# OBSTACLE v1.0 — Native Rust Compiler + C++20 OBIR Virtual Machine Build & Verification Guide

This document details the cross-platform build, test, and execution procedures for the **OBSTACLE v1.0 Native Language Foundation** (`Obstacle/native/`), which eliminates Python as a required compiler or runtime dependency.

---

## 1. Architecture Overview

1. **Stable C ABI Boundary (`Obstacle/native/include/obstacle_abi.h`)**:
   - Versioned contract (`OBS_ABI_VERSION = 0x00010000`) connecting the Rust compiler frontend (`obstacle_compiler`) and C++20 OBIR Virtual Machine (`libobstacle_vm`).
2. **C++20 OBIR Virtual Machine (`Obstacle/native/cpp-runtime/`)**:
   - Builds `libobstacle_vm.a` (static), `libobstacle_vm.so` / `obstacle_vm.dll` (shared), `obs-vm` CLI, and `test_cpp_vm` CTest suite.
3. **Native Rust Compiler Workspace (`Obstacle/native/rust-compiler/`)**:
   - Zero-external-dependency offline-first Rust compiler implementing the full **OBSTACLE Language Specification v1.0** (`store`, `change`, `seal`, `action`, `when`/`otherwise`, `match`, `loop`, `attempt`/`rescue`/`ensure`, `own`/`borrow`/`share`/`release`, `data`/`interface`/`implement`, `agent`, `network`, `world`, `entity`, `component`, and 56 reserved keywords) plus v0.1/v0.2 compatibility and `obs-native migrate`.

---

## 2. Linux Build & Test Instructions (Ubuntu / Debian)

```bash
# 1. Build and test the C++20 OBIR Virtual Machine (CMake + CTest)
cmake -S Obstacle/native/cpp-runtime -B Obstacle/native/cpp-runtime/build -DCMAKE_BUILD_TYPE=Release
cmake --build Obstacle/native/cpp-runtime/build --parallel
ctest --test-dir Obstacle/native/cpp-runtime/build --output-on-failure -V

# 2. Build and test the Native Rust Compiler (Cargo)
cargo test --manifest-path Obstacle/native/rust-compiler/Cargo.toml -- --nocapture
cargo build --release --manifest-path Obstacle/native/rust-compiler/Cargo.toml

# 3. Execute OBSTACLE v1.0 & Generation 1 programs with zero Python dependency
./Obstacle/native/rust-compiler/target/release/obs-native --version
./Obstacle/native/rust-compiler/target/release/obs-native run Obstacle/examples/v1_showcase.obs
./Obstacle/native/rust-compiler/target/release/obs-native migrate Obstacle/examples/hello.obs
```

---

## 3. Windows Build & Test Instructions (MSVC / Visual Studio 2022 or MinGW-w64)

```powershell
# 1. Configure and build C++20 OBIR Virtual Machine with CMake
cmake -S Obstacle/native/cpp-runtime -B Obstacle/native/cpp-runtime/build -DCMAKE_BUILD_TYPE=Release
cmake --build Obstacle/native/cpp-runtime/build --config Release
ctest --test-dir Obstacle/native/cpp-runtime/build -C Release --output-on-failure

# 2. Run Rust unit & acceptance tests and build obs-native.exe
cargo test --manifest-path Obstacle/native/rust-compiler/Cargo.toml
cargo build --release --manifest-path Obstacle/native/rust-compiler/Cargo.toml

# 3. Run OBSTACLE v1.0 showcase
.\Obstacle\native\rust-compiler\target\release\obs-native.exe run Obstacle\examples\v1_showcase.obs
```
