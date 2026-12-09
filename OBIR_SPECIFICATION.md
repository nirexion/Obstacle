# OBIR Intermediate Representation Specification (`OBIR_SPECIFICATION.md`)

**OBIR** (OBSTACLE Intermediate Representation) is the typed, register-based instruction format produced by the OBSTACLE compiler (`Obstacle/compiler/ir/obir.py`) and executed by the OBIR Virtual Machine (`Obstacle/runtime/interpreter.py`).

- **Format Version**: `0.1.0` (`OBIR_FORMAT_VERSION = "0.1.0"`)
- **File Extension**: `.obir`

---

## 1. File Container Format

A serialized `.obir` file produced by `obs build` consists of two sections:

1. **Human-Readable Disassembly Header**: Commented lines (`#`) and formatted assembly listings showing module metadata, function blocks, registers, and source line mappings (`; line N`).
2. **Canonical JSON Payload**: Delimited by the marker line `# --- OBIR JSON PAYLOAD ---`, followed by a single-line JSON document prefixed with `# ` that stores the exact instruction stream, register targets, operand arrays, and `(line, column)` source coordinates.

### JSON Schema (`OBIR v0.1.0`)

```json
{
  "obir_version": "0.1.0",
  "module": "ModuleName",
  "functions": [
    {
      "name": "add",
      "params": ["a:Int", "b:Int"],
      "return_type": "Int",
      "instructions": [
        {"op": "PARAM", "dst": "%r0", "args": ["a"], "line": 3, "column": 1},
        {"op": "STORE_VAR", "dst": "a", "args": ["%r0"], "line": 3, "column": 1},
        {"op": "RET_VOID", "dst": null, "args": [], "line": 3, "column": 1}
      ]
    }
  ],
  "instructions": [
    {"op": "HALT", "dst": null, "args": [], "line": 10, "column": 1}
  ]
}
```

---

## 2. Complete Instruction Set Reference (35 Opcodes)

Every instruction is validated against `OBIR_OPCODE_SPEC`:

### 2.1 Constants & Literals

| Opcode | `dst` Required | `args` Count | Semantics |
| :--- | :---: | :---: | :--- |
| `CONST_INT` | Yes (`%rN`) | 1 (`int` string) | Load 64-bit integer literal into register `dst`. |
| `CONST_FLOAT` | Yes (`%rN`) | 1 (`float` string) | Load 64-bit float literal into register `dst`. |
| `CONST_STR` | Yes (`%rN`) | 1 (JSON string) | Decode JSON string literal into register `dst`. |
| `CONST_BOOL` | Yes (`%rN`) | 1 (`"true"`\|`"false"`) | Load boolean literal into register `dst`. |

### 2.2 Variable & Parameter Binding

| Opcode | `dst` Required | `args` Count | Semantics |
| :--- | :---: | :---: | :--- |
| `PARAM` | Yes (`%rN`) | 1 (`param_name`) | Bind incoming function call argument to register `dst`. |
| `LOAD_VAR` | Yes (`%rN`) | 1 (`var_name`) | Look up variable in lexical scope chain and copy value to `dst`. |
| `STORE_VAR` | Yes (`var_name`) | 1 (`%rSrc`) | Store register value into variable `dst` in current scope. |

### 2.3 Arithmetic, Matrix & Comparison Operations

| Opcode | `dst` Required | `args` Count | Semantics |
| :--- | :---: | :---: | :--- |
| `ADD` | Yes (`%rN`) | 2 (`%rL`, `%rR`) | Numeric addition, string concatenation, or element-wise Tensor addition. |
| `SUB` | Yes (`%rN`) | 2 (`%rL`, `%rR`) | Numeric or element-wise Tensor subtraction. |
| `MUL` | Yes (`%rN`) | 2 (`%rL`, `%rR`) | Numeric or element-wise Tensor multiplication. |
| `DIV` | Yes (`%rN`) | 2 (`%rL`, `%rR`) | Division (raises `[RuntimeError] Division by zero` if divisor is 0). |
| `MOD` | Yes (`%rN`) | 2 (`%rL`, `%rR`) | Modulo remainder (raises `[RuntimeError] Modulo by zero` if divisor is 0). |
| `MATMUL` | Yes (`%rN`) | 2 (`%rL`, `%rR`) | 2D Tensor matrix multiplication `(M, K) @ (K, N) -> (M, N)`. |
| `CMP_EQ` | Yes (`%rN`) | 2 (`%rL`, `%rR`) | Equality comparison (`==`) producing `Bool`. |
| `CMP_NEQ` | Yes (`%rN`) | 2 (`%rL`, `%rR`) | Inequality comparison (`!=`) producing `Bool`. |
| `CMP_LT` | Yes (`%rN`) | 2 (`%rL`, `%rR`) | Less-than comparison (`<`) producing `Bool`. |
| `CMP_LTE` | Yes (`%rN`) | 2 (`%rL`, `%rR`) | Less-than-or-equal comparison (`<=`) producing `Bool`. |
| `CMP_GT` | Yes (`%rN`) | 2 (`%rL`, `%rR`) | Greater-than comparison (`>`) producing `Bool`. |
| `CMP_GTE` | Yes (`%rN`) | 2 (`%rL`, `%rR`) | Greater-than-or-equal comparison (`>=`) producing `Bool`. |
| `AND` | Yes (`%rN`) | 2 (`%rL`, `%rR`) | Logical conjunction (`bool(L) and bool(R)`). |
| `OR` | Yes (`%rN`) | 2 (`%rL`, `%rR`) | Logical disjunction (`bool(L) or bool(R)`). |
| `NEG` | Yes (`%rN`) | 1 (`%rOperand`) | Arithmetic unary negation (`-x`) on scalar or Tensor. |
| `NOT` | Yes (`%rN`) | 1 (`%rOperand`) | Logical negation (`not x`). |

### 2.4 Aggregate, Struct, Model & Index Operations

| Opcode | `dst` Required | `args` Count | Semantics |
| :--- | :---: | :---: | :--- |
| `MAKE_LIST` | Yes (`%rN`) | `0..N` (`%rElem...`) | Construct a list from `N` element registers. |
| `INDEX_GET` | Yes (`%rN`) | 2 (`%rTarget`, `%rIdx`) | Read element at index (checks bounds and integer index type at runtime). |
| `INDEX_SET` | Yes (`%rTarget`) | 2 (`%rIdx`, `%rVal`) | Mutate list element at index in place. |
| `MEMBER_GET` | Yes (`%rN`) | 2 (`%rObj`, `field`) | Read named field from a `struct`/`model` instance or `.shape` from a `Tensor`. |
| `MEMBER_SET` | Yes (`%rObj`) | 2 (`field`, `%rVal`) | Mutate named field on a `struct`/`model` instance. |
| `DECL_STRUCT` | Yes (`TypeName`) | `0..N` (`field:Type`) | Register `struct` type layout and field order in VM runtime. |
| `DECL_MODEL` | Yes (`TypeName`) | `0..N` (`field:Type`) | Register `model` type layout and field order in VM runtime. |

### 2.5 Control Flow & Termination

| Opcode | `dst` Required | `args` Count | Semantics |
| :--- | :---: | :---: | :--- |
| `LABEL` | No (`None`) | 1 (`LabelName`) | Define a control-flow jump target within the current instruction stream. |
| `JUMP` | No (`None`) | 1 (`LabelName`) | Unconditionally transfer instruction pointer `ip` to `LabelName`. |
| `BRANCH_FALSE` | No (`None`) | 2 (`%rCond`, `LabelName`) | Transfer `ip` to `LabelName` if `%rCond` is falsy. |
| `CALL` | Yes (`%rN`) | `1..N` (`fn_name`, `%rArg...`) | Invoke user function, struct constructor, or built-in function and store return value in `dst`. |
| `RET` | No (`None`) | 1 (`%rVal`) | Exit current function frame and return `%rVal` to caller. |
| `RET_VOID` | No (`None`) | 0 | Exit current function frame and return `None` (`Void`). |
| `HALT` | No (`None`) | 0 | Terminate top-level module execution cleanly. |

---

## 3. Validation Rules (`OBIRModule.validate`)

Before any `.obir` file or in-memory `OBIRModule` is executed by the VM, `OBIRModule.validate()` enforces the following invariants and raises `OBIRValidationError` (`[OBIRError]`) on violation:

1. **Schema & Version Check**: `obir_version` must equal `"0.1.0"`, and `module` must be a non-empty string.
2. **Opcode Legality**: Every instruction `op` must exist in `OBIR_OPCODE_SPEC`.
3. **Destination Register Contract**: Opcodes with `requires_dst = True` must specify a non-empty `dst` string; opcodes with `requires_dst = False` (`LABEL`, `JUMP`, `BRANCH_FALSE`, `RET`, `RET_VOID`, `HALT`) must have `dst = None`.
4. **Operand Arity & Type Check**: `len(args)` must fall within `[min_args, max_args]`, and all elements of `args` must be strings.
5. **Literal Syntax Check**: `CONST_INT` args must parse as base-10 integers; `CONST_FLOAT` args must parse as floats; `CONST_BOOL` args must be `"true"` or `"false"`; `CONST_STR` args must be valid JSON string literals.
6. **Label Uniqueness & Resolution**: Within every instruction stream (each function body and top-level module), `LABEL` names must be unique, and every `JUMP` or `BRANCH_FALSE` target label must exist in the same instruction stream.
7. **Stream Termination**: Every non-empty instruction stream must end with a terminal control-flow opcode (`HALT`, `RET`, or `RET_VOID`).
