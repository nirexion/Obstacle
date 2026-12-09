# OBSTACLE Generation 1 Architecture & AGI + Game Development Ecosystem Report

Repository: `https://github.com/nirexion/Obstacle`  
Target Branch: `feat/generation-1-agi-game-ecosystem`  
Language & OBIR Baseline: `obstacle-lang v0.1.0` / `OBIR v0.1.0`

---

## 1. Current Architecture Report

Prior to Generation 1 of the AGI + Game Development Ecosystem expansion, the OBSTACLE repository consisted of two synchronized compiler and tooling stacks:

1. **Canonical Python Compiler, Toolchain & OBIR Virtual Machine (`Obstacle/`)**:
   - **Lexer (`Obstacle/compiler/lexer/`)**: Indentation-aware scanner (`INDENT` / `DEDENT` stack) recognizing core keywords (`let`, `mut`, `fn`, `return`, `if`, `elif`, `else`, `for`, `while`, `in`, `import`, `export`, `true`, `false`, `and`, `or`, `not`), primitive/composite type identifiers (`int`, `float`, `str`, `bool`, `void`, `List`, `Dict`, `Tensor`, `Model`, `Dataset`, `Optimizer`), and operators.
   - **Parser (`Obstacle/compiler/parser/`)**: Recursive-descent parser constructing strongly typed AST nodes (`Program`, `ImportStmt`, `VarDecl`, `AssignStmt`, `FnDecl`, `ReturnStmt`, `IfStmt`, `WhileStmt`, `ForRangeStmt`, `ForInStmt`, `ExprStmt`, `BinaryExpr`, `UnaryExpr`, `CallExpr`, `IndexExpr`, `MemberExpr`, `ListLiteral`, `DictLiteral`).
   - **Module Resolver (`Obstacle/compiler/modules/resolver.py`)**: Multi-file dependency graph resolver with deterministic topological sort, cycle detection, and exported symbol table linking.
   - **Static Type Checker (`Obstacle/compiler/semantic/analyzer.py`)**: Lexical scope tracker validating variable mutability (`let` vs `mut`), function signatures, return paths, branch conditions, and loop iterables.
   - **OBIR Generator & Validator (`Obstacle/compiler/ir/obir.py`)**: Stack-based intermediate representation (`OBIR v0.1.0`) supporting JSON serialization, schema validation, and source-line mappings.
   - **Deterministic OBIR VM & Interactive Debugger (`Obstacle/runtime/interpreter.py`, `Obstacle/compiler/debugger/debugger.py`)**: Stack machine with step-budget enforcement, call frames, breakpoints, and variable watch inspection.
   - **Developer Toolchain**: Canonical code formatter (`obs fmt`), JSON-RPC Language Server (`obs lsp`), and VS Code Extension (`Obstacle/editors/vscode/`).
2. **Full-Stack Web Workbench & Isomorphic TypeScript Compiler (`server.ts`, `src/obstacle/`, `src/components/`)**:
   - Express + Vite server (`server.ts`) mounting `/api/compile` backed by the Python compiler pipeline (`Obstacle/cli/bridge.py`) and an in-browser TypeScript compiler (`src/obstacle/`) powering the interactive **OBSTACLE Studio** (`src/App.tsx`, `src/components/PipelineInspector.tsx`).

---

## 2. Existing Feature Inventory

| Subsystem | Pre-Existing Status (v0.1.0 / v1.1) | Verification Coverage |
| :--- | :--- | :--- |
| Indentation-sensitive Lexer & Recursive-Descent Parser | Production | `test_lexer.py`, `test_parser.py` |
| Static Type Checker (`int`, `float`, `str`, `bool`, `void`, `List<T>`, `Dict<K,V>`) | Production | `test_semantic.py` |
| Multi-File Module System (`import` / `export`) | Production | `test_modules_and_cli.py` |
| Stack-Based Intermediate Representation (`OBIR v0.1.0`) | Production | `test_obir_validation.py` |
| Deterministic OBIR Virtual Machine & Step Debugger (`obs debug`) | Production | `test_interpreter.py`, `test_debugger.py` |
| Code Formatter (`obs fmt`) & LSP Server (`obs lsp`) | Production | `test_formatter.py`, `test_lsp.py` |
| Native `world`, `agent`, `npc` Declarations (`{ ... }` & `:` blocks) | **Added in Generation 1** | `test_generation1_agi_engine.py` |
| 3D Math Library (`Vec2`, `Vec3`, `Quat`, `Mat4`) | **Added in Generation 1** | `test_generation1_agi_engine.py` |
| Entity-Component-System (ECS) & Scene Graph + glTF 2.0 Export | **Added in Generation 1** | `test_generation1_agi_engine.py` |
| Deterministic Fixed-Step Simulation & 32-bit FNV-1a Checksums | **Added in Generation 1** | `test_generation1_agi_engine.py` |
| AGI Reasoning, Vector Memory & Permission Boundary Sandbox | **Added in Generation 1** | `test_generation1_agi_engine.py` |

---

## 3. Technical Debt and Compatibility Risks

1. **Brace Blocks `{ ... }` Inside an Indentation-Sensitive Lexer**:
   - *Risk*: The target AGI & Game Engine syntax uses C/Rust-style brace declarations (`world FantasyWorld { physics: real_time ... }`, `agent Architect { ... }`, `npc Guardian { ... }`), whereas existing `.obs` files use Python-style `:` + `INDENT`/`DEDENT` blocks, and `{` / `}` inside expressions denote dictionary literals.
   - *Resolution*: The lexer suppresses `NEWLINE`/`INDENT`/`DEDENT` emission when `brace_depth > 0`. In Generation 1, the parser supports **both** `{ ... }` brace blocks and `:` indented blocks for top-level `world`, `agent`, and `npc` declarations without altering expression-level dictionary literal parsing.
2. **Contextual vs. Reserved Keywords (`world`, `agent`, `npc`)**:
   - *Risk*: Turning `world`, `agent`, or `npc` into hard lexer keywords would break existing identifier usage (including `observe: world` inside an `npc` block or existing lexer unit tests).
   - *Resolution*: `world`, `agent`, and `npc` are parsed as contextual top-level declaration keywords when followed by a declaration name (`IDENTIFIER` or `TYPE_IDENTIFIER`), while `World`, `Agent`, `NPC`, `Vec2`, `Vec3`, `Quat`, `Mat4`, `Entity`, `Scene`, and `Simulation` are registered in `TYPE_KEYWORDS`.
3. **OBIR v0.1.0 Opcode Compatibility**:
   - *Risk*: Adding custom opcodes to `OBIR v0.1.0` would break existing `.obir` validators or serialized artifacts.
   - *Resolution*: `EngineDecl` nodes (`world`, `agent`, `npc`) lower cleanly to standard `OBIR v0.1.0` `CONST_STR`, `CALL __obs_declare_<kind>`, and `MUT_ALLOC` instructions, preserving 100% compatibility with `validate_obir_module` and `OBIRDebugger`.

---

## 4. Proposed Target Architecture (Generations 1–7)

```
┌────────────────────────────────────────────────────────────────────────────┐
│                        OBSTACLE SOURCE (.obs)                              │
│   General-Purpose Code  │  world <Name> {}  │  agent <Name> {}  │  npc {}  │
└────────────────────────────────────┬───────────────────────────────────────┘
                                     ▼
┌────────────────────────────────────────────────────────────────────────────┐
│                 COMPILER FRONTEND & STATIC VERIFIER                        │
│  Lexer ──► Parser (AST + EngineDecl) ──► ModuleResolver (stdlib + user)    │
│        ──► SemanticAnalyzer (Type System + AGI Permission Boundary Check)  │
└────────────────────────────────────┬───────────────────────────────────────┘
                                     ▼
┌────────────────────────────────────────────────────────────────────────────┐
│                    OBIR v0.1.0 INTERMEDIATE REPRESENTATION                 │
│  Stack Bytecode + Source Line Map + Lowered Engine Declaration Intrinsics  │
└───────────────┬───────────────────────────────────────────┬────────────────┘
                ▼                                           ▼
┌───────────────────────────────────────┐   ┌────────────────────────────────┐
│   DETERMINISTIC GAME & SIM RUNTIME    │   │   AGI RESEARCH & AGENT ENGINE  │
│ • 3D Math (Vec2, Vec3, Quat, Mat4)    │   │ • Hierarchical Goal Planner    │
│ • Entity-Component-System (ECS)       │   │ • Episodic/Semantic Vector Mem │
│ • Hierarchical Scene Graph + glTF 2.0 │   │ • Self-Reflection Evaluator    │
│ • Fixed-Step Physics & FNV-1a Hash    │   │ • Sandboxed Tool & Audit Log   │
└───────────────────────────────────────┘   └────────────────────────────────┘
```

### Multi-Generation Evolutionary Roadmap
- **Generation 1 (Implemented Now)**: Language Foundation, Native `world`/`agent`/`npc` syntax (`{}` and `:`), Compile-Time & Runtime AGI Permission Boundaries, Standard Library (`stdlib/core`, `math`, `collections`, `io`, `network`, `ecs`, `scene`, `simulation`, `graphics`, `physics`, `audio`, `animation`, `ai`, `neural`, `agents`, `memory`, `reasoning`, `multimodal`, `game`), 3D Math, ECS, Scene Graph + glTF 2.0 summary export, Deterministic Fixed-Step Simulation with FNV-1a checksums, AGI Goal Decomposition + Vector Memory + Sandbox Audit Log, and OBSTACLE Studio Simulation Inspector.
- **Generation 2 (Planned)**: Native LLVM / WebAssembly backend lowering from OBIR, multi-threaded actor/channel concurrency, and SIMD vector math intrinsics.
- **Generation 3 (Planned)**: Real-time WebGPU / Vulkan 3D viewport renderer, PBR material pipeline, skeletal animation skinning, and rigid-body collision solver.
- **Generation 4 (Planned)**: Differentiable tensor autograd graph (`Tensor` reverse-mode AD), ONNX runtime bridge, and local multi-agent cognitive scheduler.
- **Generation 5 (Planned)**: Visual Scene Hierarchy & Node Editor, live property gizmos, and AI co-creation asset generator in OBSTACLE Studio.
- **Generation 6 (Planned)**: Autonomous self-debugging test generator, profiling flamegraphs, and deterministic replay time-travel scrubber.
- **Generation 7 (Planned)**: Cross-platform standalone packager (`obspkg bundle --target linux|windows|macos|wasm`) and signed plugin registry.

---

## 5. Dependency and Toolchain Analysis

- **Python Runtime (`>= 3.10`)**: Zero third-party runtime dependencies required for the core compiler, OBIR VM, 3D Math, ECS, Scene Graph, Deterministic Simulation, and AGI Vector Memory runtime (`Obstacle/`).
- **Web Workbench & Isomorphic Toolchain (`Node.js >= 20`)**: React 19, Vite 8, Tailwind CSS 4, Express 4, and TypeScript (`tsx`).
- **VS Code Extension (`Obstacle/editors/vscode/`)**: `vscode-languageclient` connecting to `python3 -m cli.main lsp`.

---

## 6. Generation 1 Implementation Status Matrix

| Feature / Subsystem | Status | Implementation Location |
| :--- | :--- | :--- |
| `world <Name> { ... }`, `agent <Name> { ... }`, `npc <Name> { ... }` syntax | **Implemented** | `Obstacle/compiler/parser/parser.py`, `src/obstacle/compiler.ts` |
| Compile-time AGI Permission Boundary enforcement (`control: unrestricted_os` rejection) | **Implemented** | `Obstacle/compiler/semantic/analyzer.py`, `src/obstacle/compiler.ts` |
| Runtime Sandboxed Tool Execution & Immutable Audit Log | **Implemented** | `Obstacle/runtime/engine.py`, `src/obstacle/compiler.ts` |
| 3D Math (`Vec2`, `Vec3`, `Quat`, `Mat4`, dot, cross, normalize, lerp, clamp) | **Implemented** | `Obstacle/runtime/engine.py`, `Obstacle/stdlib/math.obs` |
| Entity-Component-System (`ecs_spawn`, `ecs_add_component`, `ecs_set_velocity`, `ecs_query_count`) | **Implemented** | `Obstacle/runtime/engine.py`, `Obstacle/stdlib/ecs.obs` |
| Scene Graph & glTF 2.0 Interoperability (`scene_create`, `scene_add_node`, `scene_export_gltf_summary`) | **Implemented** | `Obstacle/runtime/engine.py`, `Obstacle/stdlib/scene.obs` |
| Deterministic Fixed-Step Simulation & 32-bit FNV-1a Checksums (`sim_step`, `sim_run_frames`, `sim_checksum`) | **Implemented** | `Obstacle/runtime/engine.py`, `Obstacle/stdlib/simulation.obs` |
| AGI Goal Decomposition, Plan Evaluation, Reflection & Vector Memory Search | **Implemented** | `Obstacle/runtime/engine.py`, `Obstacle/stdlib/ai.obs` |
| Autonomous NPC Perception & Action Selection (`npc_perceive_and_act`) | **Implemented** | `Obstacle/runtime/engine.py`, `Obstacle/stdlib/game.obs` |
| OBSTACLE Studio Live AGI & Game Engine Simulation Inspector | **Implemented** | `src/components/PipelineInspector.tsx` |
| Native Vulkan/WebGPU PBR Rasterizer & Skeletal Mesh Skinning | **Planned (Gen 3)** | `Obstacle/stdlib/graphics.obs` (descriptors implemented in Gen 1) |
| Native LLVM / WebAssembly Binary Codegen | **Planned (Gen 2)** | Currently executes via deterministic OBIR VM |
