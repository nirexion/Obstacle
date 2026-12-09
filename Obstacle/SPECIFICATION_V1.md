# OBSTACLE Programming Language Specification v1.0

**Official Language Name**: OBSTACLE  
**Source File Extension**: `.obs`  
**Intermediate Representation**: `.obir` (OBSTACLE Intermediate Representation)  
**Package Extension**: `.obspkg`  
**Primary Compiler & CLI**: `obs` / `obs-native` (Rust Frontend + C++20 OBIR Virtual Machine over C ABI `0x00010000`)  
**Specification Version**: `1.0.0`

---

## 1. Language Identity & Design Philosophy

OBSTACLE v1.0 is an independent, statically typed, natively compiled and bytecode-executed programming language created for:
1. **General-Purpose & Systems Engineering**: Explicit declaration mutability (`store`, `change`, `seal`), deterministic ownership and borrowing (`own`, `borrow`, `share`, `release`), structured error handling (`attempt`, `rescue`, `raise`, `ensure`, `recover`), and explicit concurrency (`parallel`, `spawn`, `join`, `atomic`).
2. **AI, Neural Networks & Sandboxed Agent Architectures**: First-class `agent` and `network` declarations with compile-time and runtime capability sandboxing (`capabilities: allow ...`, `autonomy: supervised`), episodic/working memory, and typed `Tensor<DType, [Shape]>` operations.
3. **AAA Game Development & Deterministic 3D Simulation**: Native `world`, `scene`, `entity`, `component`, `system`, and `on` event constructs backed by a deterministic 60Hz Entity-Component-System (ECS) and 3D scene graph runtime in C++20.

---

## 2. Reserved Keywords (Complete v1.0 Lexical Catalog)

OBSTACLE v1.0 defines 56 reserved keywords grouped by semantic domain:

| Domain | Reserved Keywords |
| :--- | :--- |
| **Declarations** | `store`, `change`, `seal` |
| **Functions** | `action`, `return`, `async`, `await` |
| **Modules & Visibility** | `module`, `import`, `export`, `private` |
| **Types & Traits** | `type`, `data`, `interface`, `implement`, `generic`, `as` |
| **Control Flow** | `when`, `otherwise`, `match`, `loop`, `while`, `for`, `in`, `break`, `continue` |
| **Error Handling** | `attempt`, `rescue`, `raise`, `ensure`, `recover` |
| **Memory & Ownership** | `own`, `borrow`, `share`, `release` |
| **Concurrency** | `parallel`, `spawn`, `join`, `atomic` |
| **Compilation & FFI** | `compile`, `inline`, `native`, `unsafe` |
| **AI & Neural Systems** | `agent`, `network`, `model`, `memory`, `goal`, `tool`, `reason`, `train`, `infer`, `allow` |
| **Game & 3D Engine** | `world`, `scene`, `entity`, `component`, `system`, `on`, `physics`, `render` |
| **Boolean & Logical** | `true`, `false`, `and`, `or`, `not` |

*(Backward Compatibility Note: Generation 0.1/0.2 keywords `let`, `mut`, `fn`, `if`, `elif`, `else`, `struct`, and `npc` remain supported in compatibility mode and can be automatically upgraded to v1.0 syntax using `obs-native migrate <file.obs>`).*

---

## 3. Declaration System (`store`, `change`, `seal`)

1. **`store` (Immutable Binding)**:
   Declares an immutable variable binding. Reassigning a `store` binding via `change` or `=` is rejected at compile time.
   ```obs
   store username: Text = "Nirexion"
   store level = 10
   ```
2. **`change` (Mutable Binding & Checked Mutation)**:
   Declares a mutable variable when introducing a new binding (or when a `: Type` annotation is present), and performs a checked mutation when reassigning an existing `change` variable.
   ```obs
   change health: Float32 = 100.0
   change health = health - 10.0
   ```
3. **`seal` (Compile-Time Constant)**:
   Declares an immutable constant whose initializer must be a compile-time evaluable constant expression.
   ```obs
   seal MAX_LEVEL = 99
   ```

---

## 4. Function System (`action`)

Functions are declared with `action`:

```obs
action calculate(a: Float32, b: Float32) -> Float32:
    return a + b

action main():
    store result = calculate(10.0, 20.0)
    show(result)
```

Supported modifiers and forms:
- **Typed Parameters & Return Type**: `action name(p1: T1, p2: T2) -> RetType:` (omitting `-> RetType` defaults to `Unit`).
- **Generic Actions**: `action identity<T>(value: T) -> T:`
- **Async Actions**: `async action fetch_tensor(path: Text) -> Result<Tensor<Float32, [64]>, Text>:`
- **Visibility & Compilation Modifiers**: `export action`, `private action`, `inline action`, `native action`.

---

## 5. Type System

### 5.1 Primitive & Built-In Types
- **Booleans**: `Bool`
- **Signed Integers**: `Int8`, `Int16`, `Int32`, `Int64` (alias `Int`)
- **Unsigned Integers**: `UInt8`, `UInt16`, `UInt32`, `UInt64`, `Byte`
- **Floating-Point**: `Float32`, `Float64`
- **Text & Characters**: `Text` (alias `String`), `Char`
- **Unit Type**: `Unit` (alias `Void`)
- **Parameterized & Composite Types**:
  - `Array<T, N>`
  - `Vector<T, N>` (e.g. `Vector<Float32, 3>`)
  - `Map<K, V>`
  - `Set<T>`
  - `Tuple<T1, T2, ...>`
  - `Option<T>` (`Some(v)`, `None`)
  - `Result<T, E>` (`Ok(v)`, `Err(e)`)
  - `Tensor<DType, [Shape]>` (e.g. `Tensor<Float32, [Batch, 3, 224, 224]>`)
  - `Pointer<T>`

### 5.2 Custom Data Types & Interfaces
```obs
data Point3D:
    x: Float32
    y: Float32
    z: Float32

interface Measurable:
    action magnitude() -> Float32

implement Measurable for Point3D:
    action magnitude() -> Float32:
        return 1.0
```

---

## 6. Operators, Precedence & Associativity

Operators are ordered from lowest precedence (1) to highest precedence (14):

| Level | Category | Operators | Associativity |
| :---: | :--- | :--- | :--- |
| 1 | Pipeline | `\|>` | Left-to-right |
| 2 | Null-Coalescing | `??` | Right-to-left |
| 3 | Logical OR | `or` | Left-to-right |
| 4 | Logical AND | `and` | Left-to-right |
| 5 | Logical NOT | `not` | Right-to-left (Prefix) |
| 6 | Comparison | `==`, `!=`, `<`, `>`, `<=`, `>=` | Non-associative / Left |
| 7 | Range | `..`, `..=` | Non-associative |
| 8 | Bitwise OR / XOR / AND | `\|`, `^`, `&` | Left-to-right |
| 9 | Bitwise Shift | `<<`, `>>` | Left-to-right |
| 10 | Additive | `+`, `-` | Left-to-right |
| 11 | Multiplicative | `*`, `/`, `%`, `@` | Left-to-right |
| 12 | Type Cast | `as` | Left-to-right |
| 13 | Unary Prefix | `-`, `+`, `~`, `own`, `borrow`, `share`, `await`, `spawn`, `atomic` | Right-to-left |
| 14 | Exponentiation & Postfix | `**` (Right), `()`, `[]`, `.`, `?.`, `?` (Left) | Right / Left |

---

## 7. Control Flow & Structured Error Handling

### 7.1 Conditional & Pattern Matching (`when`, `otherwise`, `match`)
```obs
when score >= 90:
    show("Rank S")
otherwise when score >= 75:
    show("Rank A")
otherwise:
    show("Rank B")

match level:
    1 => show("Novice")
    10 => show("Adept")
    otherwise => show("Master")
```

### 7.2 Loops (`loop`, `while`, `for`, `break`, `continue`)
```obs
for i in 0..5:
    show(i)

change count = 0
loop:
    change count += 1
    when count == 3:
        break
```

### 7.3 Error Handling (`attempt`, `rescue`, `raise`, `ensure`, `recover`, `?`)
```obs
action main():
    attempt:
        store settings = load_settings()?
        apply_settings(settings)
    rescue error:
        show(error.message)
    ensure:
        show("Cleanup complete")
```

---

## 8. Memory & Ownership Model (`own`, `borrow`, `share`, `release`)

OBSTACLE enforces compile-time ownership and lifetime invariants:
1. **Unique Ownership & Move (`own`)**: `store b = own a` transfers ownership of `a` to `b`. Any subsequent read, borrow, or release of `a` triggers a compile-time `SemanticError`.
2. **Immutable & Mutable Borrowing (`borrow`, `borrow change`)**:
   - `store ref_a = borrow a` creates an immutable borrow.
   - `store mut_ref = borrow change m` creates a mutable borrow; rejected at compile time if `m` was declared with `store` or `seal`, or if `m` is already borrowed.
3. **Explicit Shared Ownership (`share`)**: `store shared_handle = share resource` increments reference-counted shared ownership.
4. **Deterministic Resource Cleanup (`release`)**: `release resource` deterministically finalizes and invalidates `resource` in the current scope; any subsequent access to `resource` is rejected at compile time.

---

## 9. Formal EBNF Grammar (OBSTACLE v1.0)

```ebnf
Program         ::= [ ModuleDecl ] { Statement } EOF ;
ModuleDecl      ::= "module" Identifier NEWLINE ;

Statement       ::= ImportDecl
                  | VarDecl
                  | ChangeStmt
                  | ActionDecl
                  | DataDecl
                  | InterfaceDecl
                  | ImplementDecl
                  | WhenStmt
                  | MatchStmt
                  | LoopStmt
                  | WhileStmt
                  | ForStmt
                  | AttemptStmt
                  | RaiseStmt
                  | ReleaseStmt
                  | ParallelStmt
                  | UnsafeStmt
                  | AgentDecl
                  | NetworkDecl
                  | WorldDecl
                  | EntityDecl
                  | SceneDecl
                  | SystemDecl
                  | ReturnStmt
                  | BreakStmt
                  | ContinueStmt
                  | AssignOrExprStmt ;

ImportDecl      ::= "import" QualifiedIdent NEWLINE ;
QualifiedIdent  ::= Identifier { "." Identifier } ;

VarDecl         ::= ( "store" | "seal" | "change" ) Identifier [ ":" TypeAnnotation ] "=" Expression NEWLINE ;
ChangeStmt      ::= "change" TargetExpr AssignOp Expression NEWLINE ;
AssignOp        ::= "=" | "+=" | "-=" | "*=" | "/=" ;

ActionDecl      ::= [ Visibility ] [ "async" ] [ "inline" | "native" ] "action" Identifier
                    [ GenericParams ] "(" [ ParamList ] ")" [ "->" TypeAnnotation ] Block ;
Visibility      ::= "export" | "private" ;
GenericParams   ::= "<" Identifier { "," Identifier } ">" ;
ParamList       ::= Param { "," Param } ;
Param           ::= Identifier ":" TypeAnnotation ;

TypeAnnotation  ::= Identifier [ ( "<" TypeArgList ">" ) | ( "[" TypeArgList "]" ) ] ;
TypeArgList     ::= TypeArg { "," TypeArg } ;
TypeArg         ::= TypeAnnotation |INT_LIT | "[" TypeArgList "]" ;

DataDecl        ::= ( "data" | "type" ) Identifier [ GenericParams ] ":" NEWLINE INDENT { FieldDecl } DEDENT ;
FieldDecl       ::= Identifier ":" TypeAnnotation NEWLINE ;

InterfaceDecl   ::= "interface" Identifier [ GenericParams ] ":" NEWLINE INDENT { ActionSignature } DEDENT ;
ActionSignature ::= "action" Identifier "(" [ ParamList ] ")" [ "->" TypeAnnotation ] NEWLINE ;

ImplementDecl   ::= "implement" Identifier [ "for" Identifier ] ":" NEWLINE INDENT { ActionDecl } DEDENT ;

WhenStmt        ::= "when" Expression Block
                    { "otherwise" "when" Expression Block }
                    [ "otherwise" Block ] ;

MatchStmt       ::= "match" Expression ":" NEWLINE INDENT { MatchArm } DEDENT ;
MatchArm        ::= ( Expression | "otherwise" | "_" ) ( ( "=>" Statement ) | Block ) ;

LoopStmt        ::= "loop" Block ;
WhileStmt       ::= "while" Expression Block ;
ForStmt         ::= "for" Identifier "in" Expression Block ;

AttemptStmt     ::= "attempt" Block
                    "rescue" [ Identifier ] Block
                    [ "ensure" Block ] ;
RaiseStmt       ::= "raise" Expression NEWLINE ;
ReleaseStmt     ::= "release" Identifier NEWLINE ;
ParallelStmt    ::= "parallel" Block ;
UnsafeStmt      ::= "unsafe" Block ;

AgentDecl       ::= "agent" Identifier StructuredDeclBlock ;
NetworkDecl     ::= "network" Identifier StructuredDeclBlock ;
WorldDecl       ::= "world" Identifier StructuredDeclBlock ;
EntityDecl      ::= "entity" Identifier StructuredDeclBlock ;
SceneDecl       ::= "scene" Identifier [ StructuredDeclBlock | NEWLINE ] ;
SystemDecl      ::= "system" Identifier StructuredDeclBlock ;

StructuredDeclBlock ::= ":" NEWLINE INDENT { StructuredEntry } DEDENT ;
StructuredEntry ::= ( "allow" Identifier NEWLINE )
                  | ( "scene" Identifier NEWLINE )
                  | ( "component" Identifier ":" NEWLINE INDENT { StructuredEntry } DEDENT )
                  | ( Identifier ":" NEWLINE INDENT { StructuredEntry } DEDENT )
                  | ( Identifier ":" ( Expression | TypeAnnotation ) NEWLINE )
                  | ( Expression NEWLINE ) ;

Block           ::= ":" NEWLINE INDENT { Statement } DEDENT ;
```

---

## 10. Repository Migration Inventory

| Component | Legacy Python Reference (`Obstacle/`) | Native v1.0 Implementation (`Obstacle/native/`) | Status |
| :--- | :--- | :--- | :--- |
| **Lexer & Indentation** | `Obstacle/compiler/lexer/lexer.py` | `rust-compiler/src/lexer.rs` | Migrated & Extended to v1.0 |
| **Parser & Formal Grammar** | `Obstacle/compiler/parser/parser.py` | `rust-compiler/src/parser.rs` | Migrated & Extended to v1.0 |
| **AST & Type Syntax** | `Obstacle/compiler/ast/nodes.py` | `rust-compiler/src/ast.rs` | Migrated & Extended to v1.0 |
| **Static Type & Ownership Checker** | `Obstacle/compiler/semantic/analyzer.py` | `rust-compiler/src/semantic.rs` | Migrated & Extended to v1.0 |
| **Typed OBIR Generator** | `Obstacle/compiler/ir/obir.py` | `rust-compiler/src/obir.rs` | Migrated & Extended to v1.0 |
| **Canonical Formatter** | `Obstacle/compiler/formatter/formatter.py` | `rust-compiler/src/formatter.rs` | Migrated & Extended to v1.0 |
| **v0.1 -> v1.0 Migration Tool** | N/A | `obs-native migrate <file.obs>` | Implemented in v1.0 |
| **OBIR Bytecode Virtual Machine** | `Obstacle/runtime/vm.py` | `cpp-runtime/src/vm.cpp` (`libobstacle_vm.a`) | Migrated & Extended to v1.0 |
| **C ABI Boundary** | N/A | `include/obstacle_abi.h` (`0x00010000`) | Active & Verified |
