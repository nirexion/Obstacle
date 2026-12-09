# OBSTACLE Engineering Roadmap (`ROADMAP.md`)

OBSTACLE follows a staged multi-generation engineering strategy to evolve from a verified reference compiler and register virtual machine into a native high-performance systems and AI programming ecosystem.

---

## Generation 1: Python Reference Compiler & OBIR Virtual Machine (`v0.1.x` — Current)

### Released in `v0.1.0`
- [x] Indentation-aware lexical scanner (`INDENT`/`DEDENT`, line/column diagnostics).
- [x] Recursive-descent & operator-precedence parser producing typed AST nodes.
- [x] Static semantic analyzer and type checker (`Int`, `Float`, `Bool`, `String`, `Void`, `List[T]`, `Tensor`, `struct`, `model`).
- [x] Compile-time mutability enforcement (`let` vs. `mut`) across variables, list indices, and struct/model fields.
- [x] Return-path verification for non-`Void` functions.
- [x] 35-opcode register-based **OBIR** (`v0.1.0`) lowering, serializer, and strict schema/control-flow validator (`OBIRModule.validate`).
- [x] Deterministic OBIR Virtual Machine with isolated register frames, recursion support, and built-in 2D `Tensor` operations (`@`, `zeros`, `ones`, `eye`, `relu`, `sum`, `mean`).
- [x] Standalone `obstacle-lang` package (`obs` CLI: `run`, `check`, `build`, `tokens`, `ast`, `ir`, `test`) and web inspection workbench.

### Planned for `v0.2.0` – `v0.3.0` (Generation 1.x)
- [ ] Multi-file module loader and cross-file symbol resolution for `import` declarations.
- [ ] First-class dictionary/map type (`Map[K, V]`) and tuple unpacking.
- [ ] Reverse-mode automatic differentiation (`autograd`) engine in the OBIR VM for `model` parameters.
- [ ] Optional PyTorch/NumPy tensor backend acceleration when installed in the host Python environment.

---

## Generation 2: Native C++ / Rust Compiler & LLVM Backend (`v0.4.0` – `v0.9.0`)

- [ ] **Rust Front-End & OBIR Verifier**: Port the lexer, parser, semantic analyzer, and OBIR validator to Rust for sub-millisecond compilation and memory-safe tooling.
- [ ] **LLVM Native Code Generation**: Lower validated `.obir` modules directly to LLVM IR for ahead-of-time (AOT) compilation to native x86_64 and ARM64 machine executables.
- [ ] **C++ / CUDA Tensor Runtime**: Replace the Python `TensorValue` interpreter kernel with a native C++17 / CUDA tensor runtime supporting SIMD vectorization and GPU acceleration.

---

## Generation 3: Native Ecosystem & Tooling (`v1.0.0+`)

- [ ] **`obspkg` Package Manager**: Decentralized package manifest, dependency resolver, and `.obspkg` archive format.
- [ ] **Language Server Protocol (LSP)**: Real-time diagnostics, hover types, and go-to-definition for editors.
- [ ] **OBSTACLE Intelligence Framework**: Native transformer blocks, distributed training primitives, and structured agent memory architectures.
