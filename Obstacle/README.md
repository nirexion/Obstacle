# OBSTACLE Programming Language (`obstacle-lang` — Generation 3)

**OBSTACLE** (`.obs`) is an independent, statically-typed, indentation-scoped programming language combining beginner-friendly clarity (`store`, `change`, `seal`, `action`, `data`, `when`, `otherwise`, `match`, `loop`, `attempt`/`rescue`/`ensure`) with a **Native AOT Machine-Code Compiler (`--native -O3`, 22.5x faster than Python 3.11)**, **SSA LLVM IR Emitter (`--emit-llvm`)**, **Static Ownership & Borrow Checker (`E501`–`E506`)**, **Structured Concurrency & Channels (`async action`, `spawn`, `await`, `Channel`)**, **Package Manager (`obs pkg` + SHA-256 `obstacle.lock`)**, a **Native C++20 OBIR VM (`libobstacle_vm` + C ABI `v1.0.0`)**, a **Native Rust Frontend**, and an **Offline Web & Android IDE**.

---

## Quick Start

```bash
# Install the `obs` CLI cleanly
pip install .
# Or from repository root: bash scripts/install.sh

# Verify toolchain health
obs --version
obs doctor

# Start the interactive REPL
obs repl

# Create and run a new project
obs new my_app
obs run my_app/src/main.obs

# Run the verified beginner curriculum
obs run examples/tutorial/01_hello.obs
obs run examples/tutorial/06_collections_and_errors.obs
```

---

## Learn OBSTACLE in 60 Seconds

```obstacle
module Welcome

seal MAX_USERS: Int = 100

data Profile:
    name: Text
    score: Int

action greet(name: Text, prefix: Text = "Hello") -> Text:
    return prefix + ", " + name + "!"

store user = Profile(name = "Ada", score = 95)
change bonus = 0
for n in 1..=3:
    change bonus += n

show(greet(name = user.name))
show("Total: " + ((user.score + bonus) as Text) + " / " + (MAX_USERS as Text))

attempt:
    when user.score < 0:
        raise "Negative score"
rescue err:
    show("Handled: " + err.message)
ensure:
    show("Done!")
```

For the full multi-lesson guide, see [`docs/BEGINNER_TUTORIAL.md`](./docs/BEGINNER_TUTORIAL.md) and [`examples/tutorial/`](./examples/tutorial/).

---

## CLI Commands (`obs`)

- `obs run <file.obs|file.obir> [--native]` — Compile & execute `.obs` source (VM or Native AOT) or run compiled `.obir` bytecode.
- `obs check <file.obs|file.obir>` — Static lexical, syntax, module, type, and ownership/borrow (`E501`–`E506`) verification.
- `obs build <file.obs> [--native [--opt O0|O1|O2|O3] | --emit-llvm] [-o out]` — Compile `.obs` into portable `.obir`, a standalone native AOT executable, or SSA LLVM IR (`.ll`).
- `obs bench <file.obs> [--runs N]` — Benchmark Native AOT execution time and binary size.
- `obs pkg <init|add|remove|install|list|verify>` — Manage `obstacle.toml`, `.obstacle/packages/`, and SHA-256 `obstacle.lock`.
- `obs repl` — Interactive OBSTACLE REPL (`:help`, `:vars`, `:clear`, `:quit`).
- `obs new <name>` — Scaffold a new project (`obstacle.toml`, `src/main.obs`, `tests/`).
- `obs fmt <files|dirs> [--check]` — Canonical formatter with semantic-invariance verification (`obs format` alias).
- `obs lint <files|dirs> [--strict] [--json]` — Static analyzer (`W101`–`W106`: unused vars, unmutated `change`, unreachable code, shadowing, self-comparisons, constant conditions).
- `obs debug <file.obs|file.obir>` — OBIR debugger with breakpoints, stepping, locals, and rescue unwinding.
- `obs lsp` — Language Server Protocol (stdio JSON-RPC) for VS Code and LSP editors.
- `obs inspect <tokens|ast|ir> <file.obs>` — Inspect compiler pipeline artifacts.
- `obs test` — Execute the complete unit and conformance test suite (95/95 tests).
- `obs doctor` — Inspect environment, `g++` native AOT readiness, and runtime health.

---

## Package Layout

- `compiler/` — Lexer, parser, AST, module resolver, semantic analyzer, static borrow checker (`E501`–`E506`), OBIR emitter, Native AOT C++20 + SSA LLVM IR backend (`codegen/`), package manager (`pkg/`), formatter, and static linter.
- `runtime/` — Python OBIR Virtual Machine (with `ObstacleTask` thread pool + `ObstacleChannel`), OBIR debugger, and stdlib builtins.
- `stdlib/` — Standard library modules (`core`, `text`, `collections`, `math`, `io`, `json`, `testing`, `tensor`, `ai`, `ecs`, `scene`, `simulation`, etc.).
- `native/` — Native C++20 OBIR VM (`cpp-runtime/`, C ABI `v1.0.0`) and Native Rust compiler (`rust-compiler/`).
- `lsp/` & `editors/vscode/` — JSON-RPC Language Server, TextMate syntax grammar, and VS Code extension.
- `android-ide/` — Capacitor + Gradle Android APK IDE wrapper.
- `docs/` & `examples/` — Beginner tutorial, language spec v1.0, evolution audit, benchmarks (`examples/benchmarks/compute_bench.obs`), and runnable examples.
- `tests/` — Complete automated test suite (`unittest`).

---

## Documentation & Next Generation

See the root [`../README.md`](../README.md), [`docs/BEGINNER_TUTORIAL.md`](./docs/BEGINNER_TUTORIAL.md), [`docs/UNIVERSAL_EVOLUTION_AUDIT.md`](./docs/UNIVERSAL_EVOLUTION_AUDIT.md), and [`ROADMAP.md`](./ROADMAP.md) for the complete language manual, Generation 3 benchmark numbers, and Generation 4 roadmap.
