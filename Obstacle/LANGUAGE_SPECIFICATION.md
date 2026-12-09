# OBSTACLE Language Specification (v0.1.0 — Generation 1)

This specification defines the syntax, type system, semantic rules, and runtime behavior of the **OBSTACLE** programming language as implemented in `obstacle-lang` v0.1.0.

---

## 1. Source File Structure & Encoding

- OBSTACLE source files use the `.obs` extension and UTF-8 encoding.
- Programs consist of an optional `module <Identifier>` declaration followed by top-level statements and declarations (`import`, `struct`, `model`, `fn`, `let`, `mut`, control flow, and expression statements).
- Comments start with `#` and extend to the end of the line.
- Block structure is defined by significant leading whitespace (4 spaces per indentation level recommended).

---

## 2. Type System

OBSTACLE is statically typed. Every variable binding, function parameter, struct field, and function return signature carries an explicit type annotation.

### 2.1 Primitive Types

| Type | Description | Examples |
| :--- | :--- | :--- |
| `Int` | 64-bit signed integer | `0`, `42`, `-19` |
| `Float` | 64-bit IEEE-754 floating-point number | `3.14159`, `0.5`, `-2.0` |
| `Bool` | Logical truth value | `true`, `false` |
| `String` | Immutable UTF-8 text string | `"OBSTACLE"`, `"line\n"` |
| `Void` | Absence of a return value in functions | `fn log(msg: String) -> Void:` |

### 2.2 Collection & AI-Native Types

| Type | Description | Examples |
| :--- | :--- | :--- |
| `List[T]` | Homogeneous or dynamic list of elements | `[1, 2, 3]`, `[[1.0, 2.0], [3.0, 4.0]]` |
| `Tensor` | Multi-dimensional numerical array supporting element-wise arithmetic and 2D matrix multiplication (`@`) | `zeros(3, 3)`, `ones(2, 4)`, `eye(3)` |

### 2.3 Composite Types (`struct` and `model`)

Users can define structured record types via `struct` and neural module state structures via `model`:

```obstacle
struct Vector2D:
    x: Float
    y: Float

let v: Vector2D = Vector2D(3.0, 4.0)
print(v.x)
```

---

## 3. Variables and Mutability (`let` vs. `mut`)

OBSTACLE enforces strict mutability rules at compile time:

- **`let` (Immutable Binding)**: Cannot be reassigned after initialization. Attempting to reassign a `let` variable or mutate one of its fields produces a compile-time `[TypeError]`.
- **`mut` (Mutable Binding)**: May be reassigned with `=` or compound assignment operators (`+=`, `-=`, `*=`, `/=`) using a value of a compatible type.

```obstacle
let max_limit: Int = 100
mut score: Int = 50
score = score + 25
score += 10
```

---

## 4. Operators and Precedence

From highest to lowest precedence:

1. **Postfix**: Function calls `f(x)`, index access `arr[i]`, field access `obj.field`
2. **Unary**: Arithmetic negation `-x`, logical negation `not x`
3. **Multiplicative**: `*`, `/`, `%`, `@` (matrix multiplication)
4. **Additive**: `+`, `-`
5. **Comparison**: `<`, `<=`, `>`, `>=`
6. **Equality**: `==`, `!=`
7. **Logical AND**: `and`
8. **Logical OR**: `or`

### Type Rules for Operators

- `+` supports numeric addition (`Int`/`Float`), string concatenation if either operand is `String`, and element-wise `Tensor` addition.
- `-`, `*`, `/` support numeric operands (`Int`, `Float`) and `Tensor` operands.
- `/` on two `Int` operands performs integer floor division (`//` semantics) when exact or integer arithmetic is used in `Int` expressions, and raises a source-mapped `[RuntimeError] Division by zero` if the divisor is `0`.
- `%` requires numeric operands and raises `[RuntimeError] Modulo by zero` if the divisor is `0`.
- `@` requires `Tensor` operands with compatible 2D shapes `(M, K) @ (K, N) -> (M, N)`.
- `and`, `or`, `not` require `Bool` operands.

---

## 5. Control Flow

### 5.1 Conditionals (`if` / `elif` / `else`)

Conditions must evaluate to `Bool` (checked statically by the semantic analyzer).

```obstacle
if score >= 100:
    print("Master")
elif score >= 50:
    print("Intermediate")
else:
    print("Beginner")
```

### 5.2 Loops (`for` and `while`)

`for` loops iterate over `range(...)` or `List[T]` expressions. The loop variable is bound as `Int` for `range(...)` or element type `T` for `List[T]`:

```obstacle
mut total: Int = 0
for i in range(1, 6):
    total += i
print(total)  # 15
```

`while` loops require a `Bool` condition:

```obstacle
mut n: Int = 3
while n > 0:
    print(n)
    n -= 1
```

`break` and `continue` are valid only inside loop bodies; using them outside a loop produces a compile-time `[TypeError]`.

---

## 6. Functions

Functions declare parameter types and an explicit return type (`-> Type`, defaulting to `Void` if omitted):

```obstacle
fn factorial(n: Int) -> Int:
    if n <= 1:
        return 1
    return n * factorial(n - 1)
```

Static checks enforced on functions:
- Argument count and parameter types are verified at every call site.
- Non-`Void` functions are statically checked to ensure every execution path returns a value of the declared return type.
- `return` outside a function body is rejected at compile time.

---

## 7. Built-in Standard Library Functions (v0.1.0)

| Signature | Description |
| :--- | :--- |
| `print(value: Any, ...) -> Void` | Format and output values to standard output. |
| `range(stop: Int) -> List[Int]` | Generate integer sequence `[0, ..., stop - 1]`. Also supports `range(start, stop)` and `range(start, stop, step)`. |
| `len(collection: Any) -> Int` | Return the length of a `List`, `String`, or outer dimension of a `Tensor`. |
| `str(value: Any) -> String` | Convert any value to its string representation. |
| `int(value: Any) -> Int` | Convert `Float`, `Bool`, or numeric `String` to `Int`. |
| `float(value: Any) -> Float` | Convert `Int`, `Bool`, or numeric `String` to `Float`. |
| `abs(x: Float) -> Float` | Return absolute magnitude of a number. |
| `sqrt(x: Float) -> Float` | Return square root of a non-negative number. |
| `zeros(rows: Int, cols: Int) -> Tensor` | Construct a 2D `Tensor` filled with `0.0`. |
| `ones(rows: Int, cols: Int) -> Tensor` | Construct a 2D `Tensor` filled with `1.0`. |
| `eye(n: Int) -> Tensor` | Construct an `n x n` 2D identity `Tensor`. |
| `relu(t: Tensor) -> Tensor` | Apply element-wise Rectified Linear Unit `max(0.0, x)`. |
| `sum(t: Tensor) -> Float` | Sum all scalar elements in a `Tensor` or `List`. |
| `mean(t: Tensor) -> Float` | Compute the arithmetic mean of all elements in a `Tensor`. |

---

## 8. Implemented vs. Planned Language Features

| Feature Area | v0.1.0 Status | Notes |
| :--- | :--- | :--- |
| Module header (`module Name`) | **Implemented** | Validated in AST and emitted into OBIR header. |
| `import` declarations | **Syntax Only** | Parsed and validated for non-empty names; multi-file linking is planned for v0.2.0. |
| Static type checking (`Int`, `Float`, `Bool`, `String`, `Void`, `List`, `Tensor`) | **Implemented** | Enforced by `SemanticAnalyzer` prior to OBIR emission. |
| `let` / `mut` enforcement | **Implemented** | Checked for variables, index targets, and struct fields. |
| Functions & recursion | **Implemented** | Full call-stack isolation in OBIR VM. |
| `struct` and `model` declarations | **Implemented** | Positional constructors and field access/mutation work in OBIR VM. |
| Automatic differentiation (`autograd`) | **Planned** | Scheduled for Generation 1.x / Generation 2. |
