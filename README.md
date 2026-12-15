# OBSTACLE Programming Language (`.obs`)

**OBSTACLE** is an independent, statically-typed, indentation-scoped programming language designed to feel as approachable as a beginner scripting language while scaling cleanly to systems software, data processing, AI/AGI agent sandboxes, neural tensors, and deterministic game simulations.

Instead of cloning existing languages, OBSTACLE introduces an original, readable vocabulary (`store`, `change`, `seal`, `action`, `data`, `when`, `otherwise`, `loop`, `match`, `attempt`, `rescue`, `ensure`) backed by a portable, verifiable register-based Intermediate Representation (**OBIR**) that runs across **Python**, **Native C++20 (`libobstacle_vm`)**, **Web**, and **Android**.

---

## Latest Platform & Release Snapshot

| Component | Current Status / Version | Details |
| :--- | :--- | :--- |
| **Language Generation** | **Generation 3 (Native AOT + Borrow Checker + Concurrency + Packages)** | Unified v1.0 syntax + Native AOT `-O3` machine code + 100% v0.1/Gen 2 compatibility |
| **Native AOT & LLVM IR** | **C++20 AOT (`--native -O3`) + SSA LLVM IR (`--emit-llvm`)** | Compiles `.obs` directly to standalone native executables (**22.5x faster than Python 3.11**) |
| **CLI & Reference Toolchain** | `obs` (`obstacle-lang` `0.1.0` packaging) | `run`, `check`, `build`, `bench`, `pkg`, `repl`, `new`, `fmt`, `lint`, `debug`, `lsp`, `inspect`, `test`, `doctor` |
| **Memory & Safety** | **Static Ownership & Borrow Checker (`E501`–`E506`)** | Compile-time move, release, aliasing-XOR-mutability, and dangling-borrow checks |
| **Concurrency** | **Structured Concurrency & Channels** | `async action`, `spawn`, `await`, and thread-safe `Channel` message queues (VM + Native AOT) |
| **Package Manager** | **`obs pkg` (`obstacle.toml` + `obstacle.lock`)** | Deterministic SHA-256 lockfiles, local/git/registry package installation, auto-discovered imports |
| **Native Runtime** | **C++20 OBIR VM `v0.2.0`** (C ABI `v1.0.0`) | Zero-dependency C++20 VM with Gen 2 opcodes, error unwinding, Maps, JSON, ECS & AGI sandbox |
| **Native Compiler Frontend** | **Rust (`obs-native`)** | Native Rust lexer, parser, semantic analyzer, and OBIR emitter |
| **Intermediate Representation** | **OBIR `0.1.0`** (`.obir`) | Deterministic register IR with strict schema/label validation and source-mapped diagnostics |
| **IDE & Editor Ecosystem** | **Web IDE + Android APK + VS Code + LSP** | Offline TypeScript compiler in browser/Android APK + JSON-RPC LSP + TextMate grammar |
| **Requirements** | Python `>= 3.10` / C++20 (`g++`) / Node `>= 20` | Zero mandatory third-party Python runtime dependencies |
| **License** | Apache-2.0 | Open source |

---

## Quick Start (5 Minutes)

### 1. Install the `obs` CLI

```bash
# Clone the repository
git clone https://github.com/nirexion/Obstacle.git
cd Obstacle

# Option A: Clean reproducible install into ~/.local (no pip/network required)
bash scripts/install.sh

# Option B: Install with pip inside a virtual environment
pip install ./Obstacle
```

Verify your environment with `obs doctor`:

```bash
obs --version
obs doctor
```

### 2. Try OBSTACLE Interactively (REPL)

```bash
obs repl
```

```text
OBSTACLE Interactive REPL — type :help for commands, :quit to exit
obs> store language = "OBSTACLE"
obs> show("Hello from " + language)
Hello from OBSTACLE
obs> 21 * 2
42
obs> :quit
```

### 3. Create & Run Your First Project

```bash
obs new hello_world
obs run hello_world/src/main.obs
```

Or run any of the verified tutorial programs immediately:

```bash
obs run Obstacle/examples/tutorial/01_hello.obs
obs run Obstacle/examples/tutorial/06_collections_and_errors.obs
```

### 4. Launch the Offline Web IDE (VS Code–Style Workbench)

```bash
npm install
npm run dev
# Open http://localhost:3000 — runs Generation 2 .obs programs natively offline!
```

> **Android Users:** Pre-built signed `.apk` releases of the offline OBSTACLE Android IDE are published automatically on the GitHub **Releases** page via `.github/workflows/android-apk.yml`.

---

## Learn OBSTACLE: Step-by-Step Language Guide

> Want a complete guided course? Read [`Obstacle/docs/BEGINNER_TUTORIAL.md`](./Obstacle/docs/BEGINNER_TUTORIAL.md) and run the 6 tested lessons in [`Obstacle/examples/tutorial/`](./Obstacle/examples/tutorial/).

### 1. Variables, Mutability & Constants (`store`, `change`, `seal`)

OBSTACLE makes mutability explicit so accidental state bugs are caught at compile time:

```obstacle
module Basics

# Immutable binding (cannot be reassigned)
store username: Text = "Ada"
store level = 10                    # Type inferred as Int

# Mutable binding (can be updated with `change`)
change score: Int = 100
change score = score + 25
change score += 10

# Compile-time immutable constant
seal MAX_LEVEL: Int = 99

show(username + " | Level: " + (level as Text) + "/" + (MAX_LEVEL as Text))
show("Score: " + (score as Text))
```

Attempting to reassign a `store` or `seal` variable triggers a beginner-friendly diagnostic (`[SemanticError] (E204)`) with an actionable `Suggestion:` telling you how to fix it. Legacy `let` and `mut` remain fully supported for v0.1 compatibility.

### 2. Functions (`action`), Defaults & Named Arguments

```obstacle
action greet(name: Text, greeting: Text = "Welcome") -> Text:
    return greeting + ", " + name + "!"

# Positional, default, and named arguments all work seamlessly
show(greet("Nirexion"))
show(greet("Nirexion", "Hello"))
show(greet(greeting = "Hi", name = "Builder"))
```

### 3. Control Flow (`when`/`otherwise`, `match`, `loop`, `for`, Ranges)

```obstacle
# Clean conditionals with when / otherwise when / otherwise
store temp: Int = 24
when temp >= 30:
    show("Hot")
otherwise when temp >= 20:
    show("Comfortable")
otherwise:
    show("Cool")

# Pattern matching with inline or block arms
store role = "architect"
match role:
    "architect" => show("Tier: System Architect")
    "builder" => show("Tier: Builder")
    _ => show("Tier: Explorer")

# Inclusive (1..=5) and exclusive (0..5) ranges, plus break / continue
change total = 0
for n in 1..=5:
    when n == 3:
        continue
    change total += n
show("Sum skipping 3: " + (total as Text))

# Counted repeat loops
change ticks = 0
loop 4:
    change ticks += 1
show("Ticks: " + (ticks as Text))
```

### 4. Structured Data (`data`)

```obstacle
data Player:
    name: Text
    health: Int

# Construct by position or by field name
store hero = Player(name = "Aria", health = 100)
show(hero.name + " HP: " + (hero.health as Text))
```

### 5. Safe Error Handling (`attempt`/`rescue`/`ensure`, `Result`, `?`)

OBSTACLE gives you both structured recovery blocks (`attempt`/`rescue`/`ensure`) and explicit `Result` (`Ok`/`Err`) / `Option` (`Some`/`None`) error propagation via `?`:

```obstacle
action safe_divide(a: Int, b: Int) -> Result:
    when b == 0:
        return Err("Cannot divide by zero")
    return Ok(a / b)

action compute_ratio(x: Int, y: Int) -> Result:
    store quotient = safe_divide(x, y)?    # Propagates Err automatically
    return Ok(quotient * 10)

show(unwrap_or(compute_ratio(20, 4), -1))  # 50
show(unwrap_or(compute_ratio(20, 0), -1))  # -1

attempt:
    raise "Disk quota reached"
rescue err:
    show("Recovered cleanly: " + err.message)
ensure:
    show("Cleanup complete")
```

### 6. Explicit Type Conversions (`as`)

```obstacle
store raw_count: Float64 = 42.9
store whole: Int = raw_count as Int        # 42
store label: Text = (whole as Text) + " items"
show(label)
```

### 7. Standard Library (`text`, `collections` & `Map`, `json`, `math`, `io`, `testing`)

```obstacle
import text
import collections
import json

store clean = text_upper(text_trim("  obstacle gen 2  "))
store words = text_split(clean, " ")
show(text_join("-", words))                # OBSTACLE-GEN-2

store config = map_new()
map_set(config, "lang", "OBSTACLE")
map_set(config, "gen", 2)
store encoded = json_stringify(config)
show(encoded)                              # {"gen":2,"lang":"OBSTACLE"}

store decoded = json_parse(encoded)
assert_eq(map_get(decoded, "lang"), "OBSTACLE")
```

### 8. Multi-File Modules (`module` & `import`)

```obstacle
# math_utils.obs
module MathUtils

action square(n: Int) -> Int:
    return n * n
```

```obstacle
# main.obs
module App
import math_utils

show(square(9))
```

### 9. Tensors, Sandboxed AI Agents & 60Hz Deterministic Game Worlds

OBSTACLE includes first-class tensor literals, matrix multiplication (`@`), deterministic 60Hz ECS worlds, 3D glTF 2.0 scene graphs, and compile-time + runtime sandboxed AGI agent boundaries:

```obstacle
module SimDemo

import ecs
import simulation
import ai

world Sanctuary {
    terrain: procedural
    weather: dynamic
    physics: enabled
    ai_controller: WorldMind
}

agent WorldMind {
    capabilities: [perception, reasoning, memory, planning]
    observe: world
    control: permitted_entities
    goal: "Maintain ecological balance"
}

npc ForestGuardian {
    intelligence: adaptive
    memory: episodic
    behavior: autonomous
}

world_bind_agent(Sanctuary, WorldMind)
store g = world_register_npc(Sanctuary, ForestGuardian, 10.0, 0.0, 20.0)
ecs_set_velocity(Sanctuary, g, 2.0, 0.0, -1.0)
store checksum = step_deterministic_60hz(Sanctuary, 60)
show("Checksum: " + (checksum as Text))
```

### 10. Static Ownership & Borrow Safety (`own`, `borrow`, `borrow mut`, `release`)

Beginner code stays clean and automatic, while performance-critical or resource-sensitive code can opt into compile-time ownership and borrow rules checked statically (`E501`–`E506`):

```obstacle
module OwnershipDemo

change buffer = "sensor-stream"
store view = borrow buffer          # Immutable borrow active
show(view)
release view                        # End borrow explicitly (or at block end)

store moved = own buffer            # Move ownership (`buffer` can no longer be used -> E501)
show(moved)
```

Compile-time checks catch:
- `E501` Use after move (`own`)
- `E502` Use after `release`
- `E503` Double `release`
- `E504` Aliasing XOR mutability (`borrow mut` conflict or mutably borrowing an immutable `store` binding)
- `E505` Mutating, moving, or releasing a binding while actively borrowed
- `E506` Returning a borrow to a local variable (dangling reference)

### 11. Structured Concurrency & Thread-Safe Channels (`async action`, `spawn`, `await`, `Channel`)

Write parallel tasks cleanly across both the OBIR VM and standalone Native AOT executables:

```obstacle
module ConcurrencyDemo

async action worker(ch: Channel, label: Text, value: Int) -> Int:
    channel_send(ch, label + "=" + (value as Text))
    return value * 2

store bus = channel_new()
store t1 = spawn worker(bus, "alpha", 21)
store t2 = spawn worker(bus, "beta", 25)

store r1 = await t1
store r2 = await t2
show("Total: " + ((r1 + r2) as Text))
show(channel_recv(bus))
show(channel_recv(bus))
```

### 12. Native AOT Compilation, LLVM IR & Measured Speed vs. Python 3.11

Compile any `.obs` program directly into an unboxed, standalone native executable (`-O3`) or inspect its SSA LLVM IR:

```bash
# Build a standalone optimized native executable
obs build Obstacle/examples/benchmarks/compute_bench.obs --native --opt O3 -o ./compute_bench
./compute_bench

# Compile & run natively in one command
obs run Obstacle/examples/benchmarks/compute_bench.obs --native

# Emit SSA textual LLVM IR (.ll)
obs build Obstacle/examples/benchmarks/compute_bench.obs --emit-llvm -o ./compute_bench.ll

# Run the built-in benchmark harness (compile + 5 runs)
obs bench Obstacle/examples/benchmarks/compute_bench.obs
```

#### Measured Head-to-Head Benchmark (`Obstacle/examples/benchmarks/compute_bench.obs`)

Workload: prime counting up to `100,000` (`9,592` primes) + `2,000,000`-iteration modular square checksum (`995993145`), verified for identical stdout across 5 runs on the same Linux container:

| Runtime | Output Verified | Best Time (5 runs) | Binary Size | Relative Speed |
| :--- | :---: | ---: | ---: | ---: |
| **OBSTACLE Native AOT (`obs build --native --opt O3`)** | Identical | **23.62 ms** | 23,256 bytes (ELF) | **22.5x faster** |
| **Python 3.11.2 (`python3`)** | Identical | 531.48 ms | Interpreter | 1.0x (baseline) |

### 13. Package Manager (`obs pkg`, `obstacle.toml`, `obstacle.lock`)

```bash
obs pkg init my_service
obs pkg add ./packages/mathkit          # Local path, git repo, or registry package
obs pkg install                         # Installs into .obstacle/packages/ + writes SHA-256 obstacle.lock
obs pkg list                            # Lists installed packages & integrity digests
obs pkg verify                          # Verifies installed packages match obstacle.lock SHA-256 hashes
obs pkg remove mathkit
```

Packages installed under `.obstacle/packages/` are automatically discovered by `import <pkg_name>` in the module resolver.

---

## Complete CLI Command Reference (`obs`)

| Command | Description |
| :--- | :--- |
| `obs run <file.obs\|file.obir> [--native]` | Compile and run an `.obs` program on the VM (or natively via `--native`), or run a portable `.obir` artifact. |
| `obs check <file.obs\|file.obir>` | Run full lexical, syntax, module, static type, and ownership/borrow (`E501`–`E506`) checks without executing. |
| `obs build <file.obs> [--native [--opt O0\|O1\|O2\|O3] [--keep-cpp] \| --emit-llvm] [-o out]` | Compile `.obs` into a portable `.obir` artifact, a standalone native AOT executable (`--native`), or SSA LLVM IR (`--emit-llvm`). |
| `obs bench <file.obs> [--runs N] [--opt O0\|O1\|O2\|O3]` | Compile with Native AOT and measure execution timing + binary size across multiple runs. |
| `obs pkg <init\|add\|remove\|install\|list\|verify>` | Manage `obstacle.toml` dependencies, install into `.obstacle/packages/`, and verify deterministic SHA-256 `obstacle.lock`. |
| `obs repl` | Launch the interactive OBSTACLE read-eval-print loop (`:help`, `:vars`, `:clear`, `:quit`). |
| `obs new <project_name> [--dir path]` | Scaffold a starter OBSTACLE project with `obstacle.toml`, `src/main.obs`, and `tests/`. |
| `obs fmt <files\|dirs> [--check] [--stdout]` | Canonically format `.obs` source files (`obs format` alias) with semantic-invariance checks. |
| `obs lint <files\|dirs> [--strict] [--json]` | Run the static analyzer catching `W101` (unused var), `W102` (unmutated `change`), `W103` (unreachable code), `W104` (shadowing), `W105` (self-comparison), and `W106` (constant condition). |
| `obs debug <file.obs\|file.obir> [-b LINE] [--commands ...]` | Interactive & scriptable OBIR debugger with line breakpoints, step-in/over/out, locals, backtrace, and error traps. |
| `obs lsp [--workspace DIR]` | Start the JSON-RPC stdio Language Server for VS Code and LSP-compatible editors. |
| `obs inspect <tokens\|ast\|ir> <file.obs>` | Inspect tokens, AST JSON, or OBIR disassembly (`obs tokens`, `obs ast`, `obs ir` aliases also supported). |
| `obs test` | Run the full built-in compiler, borrow checker, concurrency, AOT, package manager, stdlib, formatter, linter, debugger, LSP, and OBIR test suite. |
| `obs doctor` | Check Python, C++20 (`g++`), Rust, Node, and OBSTACLE Generation 3 toolchain readiness. |

---

## Architecture & Multi-Runtime Ecosystem

```text
                       ┌───────────────────────────┐
                       │    OBSTACLE Source (.obs)  │
                       └─────────────┬─────────────┘
                                     │
         ┌───────────────────────────┼───────────────────────────┐
         ▼                           ▼                           ▼
┌──────────────────┐       ┌──────────────────┐       ┌──────────────────┐
│ Reference Gen 3  │       │  Native Rust     │       │ TypeScript IDE   │
│ Compiler + Borrow│       │  Frontend        │       │ Compiler (Offline│
│ Checker + PkgMgr │       │  (obs-native)    │       │ Web & Android)   │
└────────┬─────────┘       └────────┬─────────┘       └────────┬─────────┘
         │                          │                          │
         ├──────────────────────────┐                          │
         ▼                          ▼                          ▼
┌────────────────────┐   ┌─────────────────────┐    ┌─────────────────────┐
│ Native AOT Backend │   │ Portable OBIR (.obir)│   │ Browser / Android   │
│ C++20 (-O3 ELF) &  │   │ Validated Register  │    │ Offline Execution   │
│ SSA LLVM IR (.ll)  │   │ Bytecode            │    └─────────────────────┘
└────────────────────┘   └──────────┬──────────┘
                                    │
                  ┌─────────────────┴─────────────────┐
                  ▼                                   ▼
       ┌────────────────────┐              ┌────────────────────┐
       │ Python OBIR VM &   │              │ Native C++20 OBIR  │
       │ Debugger + Tasks   │              │ VM (libobstacle_vm)│
       │ & Channels         │              │ + Stable C ABI v1  │
       └────────────────────┘              └────────────────────┘
```

### Building & Testing Native C++20 VM Locally

```bash
g++ -std=c++20 -O2 -Wall -Wextra \
  -IObstacle/native/include \
  -IObstacle/native/cpp-runtime/include \
  Obstacle/native/cpp-runtime/src/vm.cpp \
  Obstacle/native/cpp-runtime/tests/test_cpp_vm.cpp \
  -o /tmp/test_cpp_vm && /tmp/test_cpp_vm
```

### Building Native Rust + C++20 Together (CMake + Cargo)

```bash
cmake -S Obstacle/native/cpp-runtime -B build/cpp-runtime -DCMAKE_BUILD_TYPE=Release
cmake --build build/cpp-runtime --config Release
cargo test --manifest-path Obstacle/native/rust-compiler/Cargo.toml
```

### Running All Verification Suites

```bash
# 1. Stage A repository, stdlib, Android XML & workflow validation
python3 scripts/ci_validate_repo.py

# 2. Full Python compiler, Generation 2, formatter, linter, debugger, LSP & VS Code tests
PYTHONPATH=Obstacle python3 -m unittest discover -s Obstacle/tests -p "test_*.py" -v

# 3. Offline TypeScript Web/Android IDE compiler tests & production build
npm test
npm run lint
npm run build
```

---

## Honest Feature Matrix (Implemented vs. Roadmap)

### Verified & Working Today (Generations 1, 2 & 3)

- **Core, Gen 2 & Gen 3 Language**: `store`, `change`, `seal` (plus `let`/`mut`), `action`/`async action` (plus `fn`) with type inference, default values, and named arguments, `data` (plus `type`/`struct`/`model`), `when`/`otherwise`, `match`, `loop`, `for`/`while`, `..`/`..=`, `break`/`continue`, `attempt`/`rescue`/`ensure`, `raise`, `Ok`/`Err`/`Some`/`None`, `?` propagation, `as` casts, `own`/`borrow`/`borrow mut`/`share`/`release`, and `spawn`/`await`.
- **Native AOT Machine-Code Compiler & LLVM IR**: `obs build --native --opt O3` compiles validated OBSTACLE programs into standalone native executables (**23.62 ms** vs Python 3.11's **531.48 ms** = **22.5x faster** on `compute_bench.obs`), and `obs build --emit-llvm` emits inspectable SSA textual LLVM IR (`.ll`).
- **Static Ownership & Borrow Checker**: Compile-time `E501`–`E506` checks covering use-after-move, use-after-release, double-release, aliasing-XOR-mutability, mutation/move while borrowed, and escaping local borrows.
- **Structured Concurrency & Channels**: Real multi-threaded `async action`, `spawn`, `await`, and thread-safe `Channel` message passing across both the OBIR VM and Native AOT C++20 backend.
- **Package Manager (`obs pkg`)**: `obstacle.toml` manifest management, `.obstacle/packages/` installation, deterministic SHA-256 `obstacle.lock` verification, and automatic package discovery in `import`.
- **Diagnostics**: Structured `[LexError]`, `[ParseError]`, `[SemanticError]`, `[OBIRError]`, `[RuntimeError]` with source carets, error codes (`E101`, `E201`–`E206`, `E301`, `E501`–`E506`), and fix `Suggestion:` lines.
- **Standard Library**: `core`, `text`, `collections` (Lists + Maps), `math`, `io`, `json`, `testing`, `tensor`, `ai`, `ecs`, `scene`, `simulation`, and more (`Obstacle/stdlib/`, 19+ modules).
- **Tooling**: `obs bench`, `obs pkg`, `obs repl`, `obs new`, `obs doctor`, `obs fmt` (semantic-invariance checked), `obs lint` (`W101`–`W106`), `obs debug`, `obs lsp`, and VS Code extension (`Obstacle/editors/vscode/`).
- **Multi-Runtime & Test Verification**: **95/95** Python tests, **14/14** C++20 OBIR VM/ABI tests, **12/12** TypeScript IDE tests, Rust native frontend, and offline Web & Android APK IDE.
- **CI/CD**: Automated GitHub Actions (`.github/workflows/ci.yml`, `android-apk.yml`, `release.yml`) verifying Linux, Windows, Python, TypeScript, Rust+C++, and signed Android APK builds.

### Planned for Generation 4 (Continuous Next Generation)

- **Hosted Package Registry & Signed Packages**: Central public registry API (`registry.obstacle-lang.org`) with semantic-version solver and cryptographic package signing.
- **Direct LLVM/Cranelift JIT & SIMD Vectorization**: Native JIT tier inside the C++20 VM and automatic SIMD/LLVM vectorization for `Tensor` operations.
- **Autograd & GPU Kernels**: Reverse-mode automatic differentiation for `network`/`model` blocks and Vulkan/CUDA compute backends.
- **Full Generic Monomorphization & Trait Solver**: Compile-time specialization for user-defined generic `data`/`action` declarations and trait bounds across all backends.

---

## Documentation Index

- **[`Obstacle/docs/BEGINNER_TUTORIAL.md`](./Obstacle/docs/BEGINNER_TUTORIAL.md)** — Complete step-by-step beginner tutorial with 6 verified `.obs` lessons.
- **[`Obstacle/SPECIFICATION_V1.md`](./Obstacle/SPECIFICATION_V1.md)** — OBSTACLE Language Specification v1.0.
- **[`Obstacle/docs/UNIVERSAL_EVOLUTION_AUDIT.md`](./Obstacle/docs/UNIVERSAL_EVOLUTION_AUDIT.md)** — Transparent subsystem audit and Generation 2 Milestones 1–3 engineering log.
- **[`LANGUAGE_SPECIFICATION.md`](./LANGUAGE_SPECIFICATION.md)** & **[`GRAMMAR.md`](./GRAMMAR.md)** — Core grammar and lexical specification.
- **[`COMPILER_ARCHITECTURE.md`](./COMPILER_ARCHITECTURE.md)** & **[`OBIR_SPECIFICATION.md`](./OBIR_SPECIFICATION.md)** — Compiler pipeline and OBIR register IR specification.
- **[`Obstacle/NATIVE_FOUNDATION_GUIDE.md`](./Obstacle/NATIVE_FOUNDATION_GUIDE.md)** — Native Rust compiler, C++20 OBIR VM, and C ABI v1.0.0 guide.
- **[`MODULE_SYSTEM_GUIDE.md`](./MODULE_SYSTEM_GUIDE.md)**, **[`FORMATTER_GUIDE.md`](./FORMATTER_GUIDE.md)**, **[`DEBUGGING_GUIDE.md`](./DEBUGGING_GUIDE.md)**, **[`LANGUAGE_SERVER_GUIDE.md`](./LANGUAGE_SERVER_GUIDE.md)**, **[`VSCODE_EXTENSION_GUIDE.md`](./VSCODE_EXTENSION_GUIDE.md)** — Developer tooling guides.
- **[`INSTALLATION.md`](./INSTALLATION.md)**, **[`CONTRIBUTING.md`](./CONTRIBUTING.md)**, **[`ROADMAP.md`](./ROADMAP.md)** — Setup, contribution standards, and long-term roadmap.
