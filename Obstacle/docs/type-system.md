# OBSTACLE Static Type System

## 1. Primitive Types

| Type Name | Description | Default / Example Literal |
| :--- | :--- | :--- |
| `Int` | 64-bit signed integer (canonical default integer type) | `42`, `-10`, `1_000` |
| `Int8`, `Int16`, `Int32`, `Int64` | Explicit fixed-width signed integers | `10` |
| `Float`, `Float16`, `Float32`, `Float64` | IEEE-754 floating-point numbers (`Float` aliases `Float64`) | `3.14`, `2.5e-3` |
| `Bool` | Logical truth value | `true`, `false` |
| `String` | UTF-8 immutable string value | `"OBSTACLE"` |
| `Char` | Single Unicode scalar value | `'a'` |
| `Byte` | Unsigned 8-bit integer | `0xFF` |
| `Void` | Unit return type for procedures without a return value | — |

## 2. Composite & AI-Native Types

- **`List[T]`**: Dynamically-sized homogeneous sequence (e.g., `[1, 2, 3]` has inferred type `List[Int]`).
- **`Tensor`**: Multi-dimensional numeric array supporting elementwise arithmetic (`+`, `-`, `*`, `/`) and matrix contraction (`@`).
- **Custom `type` Structs**: User-defined product types with named, typed fields:
  ```obstacle
  type User:
      name: String
      age: Int
  ```

## 3. Typing Rules

1. **Declaration Checking**:
   If a `let` or `mut` declaration specifies a type annotation `: T`, the initializer expression's static type must equal `T` (or widen safely from `Int` to `Float`/`Float64` when explicitly annotated).
2. **Mutability Enforcement**:
   Reassigning (`=`, `+=`, etc.) to a symbol declared with `let` raises a compile-time `SemanticError` (`Cannot assign to immutable binding '...' declared with 'let'`).
3. **Arithmetic & String Concatenation**:
   - `+`, `-`, `*`, `/`, `%` on `(Int, Int)` produce `Int`.
   - `+`, `-`, `*`, `/` on `(Float64, Float64)` or mixed `(Int, Float64)` produce `Float64`.
   - `+` on `(String, String)` produces `String` concatenation. Adding `String` and `Int` without explicit conversion (`str(x)`) is a static `SemanticError`.
   - `+`, `-`, `*`, `/`, `@` on `(Tensor, Tensor)` or `(Tensor, Int|Float64)` produce `Tensor`.
4. **Comparison & Logical Operators**:
   - `==`, `!=` require compatible operand types and produce `Bool`.
   - `<`, `<=`, `>`, `>=` require numeric (`Int` / `Float64`) operands and produce `Bool`.
   - `and`, `or`, `not` require `Bool` operands and produce `Bool`.
5. **Control-Flow Conditions**:
   `if`, `elif`, and `while` conditions must statically type-check to `Bool`.
