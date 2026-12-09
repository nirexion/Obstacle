# OBSTACLE Programming Language (`obstacle-lang` v0.1.0)

**OBSTACLE** (`.obs`) is an independent, statically-typed, indentation-scoped programming language with native tensor primitives and a register-based Intermediate Representation (**OBIR**).

Generation 1 (`v0.1.0`) provides a standalone Python-implemented compiler pipeline, static type checker, OBIR serializer/validator, and deterministic OBIR Virtual Machine with zero mandatory third-party runtime dependencies.

---

## Release Metadata

| Property | Value |
| :--- | :--- |
| **Package Name** | `obstacle-lang` |
| **Release Version** | `0.1.0` (Generation 1) |
| **CLI Executable** | `obs` |
| **Source File Extension** | `.obs` |
| **Intermediate Representation Extension** | `.obir` (OBIR Schema `0.1.0`) |
| **Python Requirement** | Python `>= 3.10` |
| **License** | Apache-2.0 |

---

## Quick Start

### 1. Clean Installation

Install `obstacle-lang` into `~/.local` (or any custom prefix) and generate release distribution artifacts:

```bash
bash scripts/install.sh
```

Or install using standard `pip` in virtual environments where `pip` and `setuptools` are available:

```bash
pip install ./Obstacle
```

Verify the installed `obs` CLI in an isolated environment:

```bash
obs --version
# OBSTACLE (obs) v0.1.0 — Generation 1 OBIR Virtual Machine
```

### 2. Run Your First `.obs` Program

Create `hello.obs`:

```obstacle
module HelloWorld

fn main() -> Void:
    let name: String = "OBSTACLE"
    print("Welcome to " + name)

main()
```

Run, type-check, or compile to `.obir`:

```bash
# Execute directly through the full Lexer -> Parser -> Semantic -> OBIR -> VM pipeline
obs run Obstacle/examples/hello.obs

# Run static syntax and semantic type checking without executing
obs check Obstacle/examples/hello.obs

# Compile .obs source to a standalone validated .obir artifact
obs build Obstacle/examples/hello.obs -o hello.obir

# Execute the compiled .obir file directly on the OBIR Virtual Machine
obs run hello.obir
```

---

## CLI Command Reference

All retained `obs` commands are genuinely implemented and verified end-to-end:

| Command | Description |
| :--- | :--- |
| `obs run <file.obs\|file.obir>` | Compile and execute an `.obs` source file, or deserialize, validate, and execute a compiled `.obir` file. |
| `obs check <file.obs\|file.obir>` | Perform lexical, syntactic, and static semantic type checking on `.obs` files, or validate the schema and instructions of `.obir` files. |
| `obs build <file.obs> [-o out.obir]` | Compile an `.obs` source file into a human-readable + JSON-serialized `.obir` intermediate representation artifact. |
| `obs tokens <file.obs>` | Inspect the indentation-aware token stream (`INDENT`/`DEDENT`, keywords, literals, operators). |
| `obs ast <file.obs>` | Inspect the parsed Abstract Syntax Tree as formatted JSON. |
| `obs ir <file.obs>` | Print the lowered register-based OBIR disassembly to stdout. |
| `obs test` | Run the built-in compiler, semantic analyzer, and OBIR reliability unit test suite (`unittest`). |
| `obs --version` | Display the compiler and OBIR VM version string. |
| `obs --help` | Display CLI usage instructions. |

---

## Implemented vs. Planned Features (v0.1.0 Transparency Matrix)

### Implemented and Verified in v0.1.0 (Generation 1)

- **Lexical Analysis**: Indentation-sensitive `INDENT` / `DEDENT` block scoping, blank-line and comment handling, line/column tracking on all tokens.
- **Data Types**: `Int`, `Float`, `Bool`, `String`, `Void`, `List[T]`, `Tensor`, and composite struct types.
- **Bindings & Mutability**: Immutable `let` and mutable `mut` bindings with static reassignment and compound-assignment (`+=`, `-=`, `*=`, `/=`) enforcement.
- **Expressions & Precedence**: Arithmetic (`+`, `-`, `*`, `/`, `%`), comparison (`==`, `!=`, `<`, `<=`, `>`, `>=`), logical (`and`, `or`, `not`), unary (`-`, `not`), and matrix multiplication (`@`).
- **Control Flow**: `if` / `elif` / `else`, `while` loops, `for i in range(...)` loops (`range(stop)`, `range(start, stop)`, `range(start, stop, step)`), `break`, `continue`, `return`.
- **Functions & Recursion**: Strongly-typed function declarations (`fn name(a: Int) -> Int:`), return-path verification, lexical scoping, and recursive call frames in the OBIR VM.
- **Custom Types (`struct`) & Models (`model`)**: Field declarations, positional constructor invocation, field access (`obj.field`), and field mutation on `mut` bindings.
- **Tensor Operations**: Built-in `zeros(rows, cols)`, `ones(rows, cols)`, `eye(n)`, `relu(x)`, `sum(x)`, `mean(x)`, and 2D matrix multiplication (`A @ B`).
- **OBIR Reliability**: 35-opcode register IR (`OBIR v0.1.0`), deterministic serialization/deserialization, strict schema and control-flow validation, safe rejection of malformed `.obir` files (`[OBIRError]`), and source-mapped runtime diagnostics.

### Planned for Future Releases (Not Implemented in v0.1.0)

- Multi-file module resolution (`import` statements are parsed into the AST and checked for empty names, but cross-file symbol loading is not yet implemented).
- Automatic differentiation (`autograd`) and backward pass graphs for `model` definitions.
- Native LLVM IR code generation, C++/Rust runtime extensions, and CUDA GPU kernels (Generation 2).
- Standalone package registry and `.obspkg` dependency resolver (Generation 3).

---

## Documentation Index

- [`LANGUAGE_SPECIFICATION.md`](./LANGUAGE_SPECIFICATION.md) — Complete language reference for OBSTACLE v0.1.0.
- [`GRAMMAR.md`](./GRAMMAR.md) — Formal EBNF grammar and lexical indentation rules.
- [`COMPILER_ARCHITECTURE.md`](./COMPILER_ARCHITECTURE.md) — End-to-end architecture of the 5-stage compiler pipeline and OBIR VM.
- [`OBIR_SPECIFICATION.md`](./OBIR_SPECIFICATION.md) — Formal specification of the 35 OBIR opcodes, binary/JSON container format, and validation invariants.
- [`INSTALLATION.md`](./INSTALLATION.md) — Clean installation, isolated verification, and troubleshooting guide.
- [`CONTRIBUTING.md`](./CONTRIBUTING.md) — Developer workflow, testing requirements, and release guidelines.
- [`ROADMAP.md`](./ROADMAP.md) — Generation 1, Generation 2, and Generation 3 engineering roadmap.
