# OBSTACLE Language Specification (v0.1.0 — Generation 1)

## 1. Overview & Philosophy

**OBSTACLE** (`.obs`) is an independent, statically-typed, general-purpose and AI-native programming language. It combines indentation-delimited block structure with strict static type checking, explicit mutability (`let` vs `mut`), algebraic and structural custom types (`type`), and first-class tensor primitives (`Tensor`).

Core invariants:
1. **Explicit Mutability**: Bindings declared with `let` are immutable after initialization; bindings declared with `mut` permit reassignment.
2. **Static Type Safety with Local Inference**: All bindings, parameters, and function return signatures are statically verified before execution.
3. **Zero AI Overhead for General-Purpose Programs**: Standard computing programs (`Int`, `Float64`, `String`, `Bool`, `List`, `Map`, custom `type` structs) compile and execute without loading heavy tensor/AI runtimes.
4. **Deterministic Indentation Grammar**: Block boundaries are lexically encoded as `INDENT` and `DEDENT` tokens derived from leading whitespace stacks, following a header terminated by `:`.

---

## 2. Lexical Structure

### 2.1 Character Set & Whitespace
- Source files are UTF-8 encoded with `.obs` extension.
- Horizontal whitespace (` ` space) separates tokens and defines block indentation at line start.
- Canonical indentation step is 4 spaces (any consistent non-zero column increase pushes onto the indentation stack; dedenting must match a previously recorded indentation column).
- Comments start with `#` and extend to the end of the line. Logical lines containing only whitespace and/or a `#` comment do not emit `NEWLINE`, `INDENT`, or `DEDENT` tokens.

### 2.2 Keywords
The following identifiers are reserved keywords in OBSTACLE:

| Category | Keywords |
| :--- | :--- |
| **Modules & Declarations** | `module`, `import`, `fn`, `let`, `mut`, `type`, `struct`, `enum`, `trait` |
| **Control Flow** | `if`, `elif`, `else`, `for`, `in`, `while`, `return`, `break`, `continue`, `match` |
| **Logical & Literals** | `true`, `false`, `and`, `or`, `not` |
| **Async & AI Constructs** | `async`, `await`, `tensor`, `grad` |
| **Built-in Type Names** | `Int`, `Int8`, `Int16`, `Int32`, `Int64`, `Float`, `Float16`, `Float32`, `Float64`, `Bool`, `String`, `Char`, `Byte`, `Void`, `List`, `Array`, `Map`, `Set`, `Tuple`, `Optional`, `Result`, `Tensor` |

### 2.3 Identifiers
Identifiers begin with an ASCII letter (`a-z`, `A-Z`) or underscore (`_`) followed by zero or more ASCII letters, digits (`0-9`), or underscores.

### 2.4 Literals
- **Integer Literals (`INT_LITERAL`)**: Sequence of decimal digits (`0-9`), with optional underscore separators (e.g., `42`, `1_000_000`), or hexadecimal (`0x...`) / binary (`0b...`).
- **Floating-Point Literals (`FLOAT_LITERAL`)**: Decimal digits containing a fractional point (e.g., `3.14159`, `0.5`) and/or scientific exponent (`1e-4`, `2.5e6`).
- **String Literals (`STRING_LITERAL`)**: Enclosed in double quotes (`"..."`). Supports escape sequences `\n`, `\t`, `\r`, `\\`, `\"`, `\0`.
- **Boolean Literals (`BOOL_LITERAL`)**: `true` and `false`.

### 2.5 Operators & Delimiters
- **Arithmetic**: `+`, `-`, `*`, `/`, `%`, `**` (exponentiation), `@` (matrix/tensor multiplication)
- **Comparison**: `==`, `!=`, `<`, `<=`, `>`, `>=`
- **Assignment**: `=`, `+=`, `-=`, `*=`, `/=`
- **Arrows & Punctuation**: `->` (return type arrow), `:` (type annotation & block introducer), `,`, `.`, `(`, `)`, `[`, `]`, `{`, `}`

---

## 3. Declarations & Statements

### 3.1 Module Declaration
An OBSTACLE file may optionally declare its module namespace at the top of the file:
```obstacle
module HelloWorld
```

### 3.2 Variable Declarations (`let` and `mut`)
- `let` creates an immutable variable binding:
  ```obstacle
  let name: String = "Nirexion"
  let age: Int = 19
  let active: Bool = true
  ```
- `mut` creates a mutable variable binding that can be reassigned:
  ```obstacle
  mut score: Int = 100
  score = score + 50
  ```

### 3.3 Functions (`fn`)
Functions specify typed parameters and an explicit return type following `->`:
```obstacle
fn calculate(a: Int, b: Int) -> Int:
    return a + b
```
Functions returning no value specify `-> Void` (or omit the arrow, defaulting to `Void`).

### 3.4 Custom Types (`type`)
Structured record types are declared with the `type` keyword and an indented field block:
```obstacle
type User:
    name: String
    age: Int
```
Instances are constructed via `User(name: "Nirexion", age: 19)` or positional `User("Nirexion", 19)`, and fields are accessed with dot notation (`user.name`).

### 3.5 Control Flow (`if` / `elif` / `else`, `for`, `while`)
Conditions must evaluate to `Bool`:
```obstacle
if score >= 100:
    print("Success")
elif score >= 50:
    print("Progress")
else:
    print("Continue")
```
Iteration over ranges and collections uses `for <ident> in <iterable>:`:
```obstacle
for i in range(10):
    print(i)
```
