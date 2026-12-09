# OBSTACLE Compiler & Virtual Machine Architecture (`COMPILER_ARCHITECTURE.md`)

This document describes the internal architecture of the **OBSTACLE Generation 1** (`v0.1.0`) compiler and OBIR Virtual Machine located in `Obstacle/`.

---

## 1. End-to-End Compilation Pipeline

Every `.obs` program passes through five strictly separated stages:

```text
  .obs Source File
        │
        ▼
┌──────────────────────────────────────────────────────────┐
│ Stage 1: Indentation-Aware Lexer                         │
│ (Obstacle/compiler/lexer/lexer.py)                       │
│  • Emits Tokens with (file, line, column)                │
│  • Tracks indentation stack to emit INDENT / DEDENT      │
└──────────────────────────────────────────────────────────┘
        │  list[Token]
        ▼
┌──────────────────────────────────────────────────────────┐
│ Stage 2: Recursive-Descent & Precedence Parser           │
│ (Obstacle/compiler/parser/parser.py)                     │
│  • Produces strongly-typed AST dataclasses               │
│  • Enforces statement & expression grammar               │
└──────────────────────────────────────────────────────────┘
        │  Program (AST)
        ▼
┌──────────────────────────────────────────────────────────┐
│ Stage 3: Static Semantic Analyzer & Type Checker         │
│ (Obstacle/compiler/semantic/analyzer.py)                 │
│  • Lexical SymbolTable with parent scope chaining        │
│  • Verifies type compatibility, mutability (let vs mut), │
│    function return paths, loop break/continue placement  │
└──────────────────────────────────────────────────────────┘
        │  Validated Program (AST)
        ▼
┌──────────────────────────────────────────────────────────┐
│ Stage 4: OBIR Lowering & Validator                       │
│ (Obstacle/compiler/ir/obir.py)                           │
│  • Lowers AST into 35-opcode register-based OBIRModule   │
│  • Validates opcode arity, register bindings, labels     │
│  • Serializes/deserializes standalone .obir artifacts    │
└──────────────────────────────────────────────────────────┘
        │  OBIRModule (.obir)
        ▼
┌──────────────────────────────────────────────────────────┐
│ Stage 5: OBIR Virtual Machine                            │
│ (Obstacle/runtime/interpreter.py)                        │
│  • Executes ONLY OBIRModule instructions (never AST)     │
│  • Frame-isolated register file & lexical scope chain    │
│  • Pre-indexed label jump tables & source-mapped errors  │
└──────────────────────────────────────────────────────────┘
```

---

## 2. Module Directory Layout

```text
Obstacle/
├── cli/
│   └── obs.py                  # Unified CLI entry point (`obs`)
├── compiler/
│   ├── diagnostics/
│   │   └── errors.py           # SourceLocation, LexerError, ParseError, TypeError, OBIRValidationError, RuntimeError
│   ├── lexer/
│   │   ├── tokens.py           # TokenType enum, KEYWORDS map, Token dataclass
│   │   └── lexer.py            # Indentation-aware lexical scanner
│   ├── parser/
│   │   ├── ast_nodes.py        # Immutable/typed AST node dataclasses
│   │   └── parser.py           # Recursive-descent & operator-precedence parser
│   ├── semantic/
│   │   └── analyzer.py         # SymbolTable, Symbol, and static SemanticAnalyzer
│   └── ir/
│       └── obir.py             # OBIRInstruction, OBIRFunction, OBIRModule, OBIRGenerator, schema validator
├── runtime/
│   └── interpreter.py          # OBIR Virtual Machine (`Interpreter`, `VMFrame`, `TensorValue`)
├── examples/                   # End-to-end verified .obs programs
└── tests/                      # Unit, semantic, and OBIR reliability test suites
```

---

## 3. Component Design Details

### 3.1 Diagnostics (`compiler/diagnostics/errors.py`)

All errors inherit from `ObstacleError` and carry a mandatory `SourceLocation(file, line, column)` plus a stage identifier:
- `LexerError` (`[LexerError] file:line:col — message`)
- `ParseError` (`[ParseError] file:line:col — message`)
- `TypeError` (`[TypeError] file:line:col — message`)
- `OBIRValidationError` (`[OBIRError] file:line:col — message`)
- `RuntimeError` (`[RuntimeError] file:line:col — message`)

### 3.2 Semantic Analysis (`compiler/semantic/analyzer.py`)

The semantic analyzer performs a two-phase walk over top-level declarations:
1. **Declaration Registration**: Registers built-in functions (`print`, `range`, `len`, `zeros`, `ones`, `eye`, `relu`, `sum`, `mean`, etc.), user `struct` and `model` definitions, and top-level `fn` signatures so mutually recursive functions and forward calls resolve cleanly.
2. **Body Verification**: Checks every statement and expression in nested `SymbolTable` scopes:
   - Tracks `mutable: bool` on every `Symbol`.
   - Walks compound lvalues (`arr[i]` and `obj.field`) back to their root symbol to reject mutations on `let` bindings.
   - Verifies that all non-`Void` functions terminate with a `return` across all `if`/`elif`/`else` branches (`_block_always_returns`).

### 3.3 OBIR Generator (`compiler/ir/obir.py`)

`OBIRGenerator` lowers the validated AST into linear register instructions (`%r0`, `%r1`, ...) and control-flow labels (`L0`, `L1`, ...):
- Functions are lowered into self-contained `OBIRFunction` blocks with explicit `PARAM` instructions and a guaranteed trailing `RET_VOID`.
- Loops (`for` and `while`) maintain a `loop_stack` of `(continue_label, break_label)` pairs so `break` and `continue` lower directly to unconditional `JUMP` instructions.
- Every generated `OBIRModule` is validated against `OBIR_OPCODE_SPEC` before returning.

### 3.4 OBIR Virtual Machine (`runtime/interpreter.py`)

The VM (`Interpreter.execute_obir`) executes `OBIRModule` instructions directly:
- **Zero AST Dependency**: The runtime does not import or inspect `ast_nodes.py`. It executes the same instruction stream whether launched from `obs run program.obs` or `obs run program.obir`.
- **Call Frame Isolation**: Each function invocation creates a fresh `VMFrame` with its own register file (`registers: dict[str, Any]`), local scope dictionary, and precomputed `label_map: dict[str, int]` mapping label names to instruction indices.
- **Cycle Protection**: Enforces a configurable instruction step budget (`max_steps = 250,000`) to halt runaway infinite loops deterministically.
