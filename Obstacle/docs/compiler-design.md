# OBSTACLE Compiler Design & Architecture

## 1. Modular Pipeline

The OBSTACLE Generation-1 compiler is structured into strictly isolated subsystems:

1. **Source Reader & Diagnostics (`compiler/diagnostics/errors.py`)**:
   Maintains source spans (`line`, `column`, `length`, `source_line`) and formats structured compiler diagnostics (`LexError`, `ParseError`, `SemanticError`, `ObstacleRuntimeError`).
2. **Lexer (`compiler/lexer/tokens.py`, `compiler/lexer/lexer.py`)**:
   Single-pass scanner with an indentation stack (`[0]`). Tracks logical vs. physical lines (suppressing `NEWLINE`/`INDENT`/`DEDENT` inside nested `()`, `[]`, `{}` and ignoring blank or comment-only lines), scans numeric literals (`Int` and `Float` with scientific notation and underscore separators), string literals with escape resolution, multi-character operators (`->`, `==`, `!=`, `<=`, `>=`, `+=`, `-=`, `*=`, `/=`, `**`), keywords, type keywords, and identifiers.
3. **Parser & AST (`compiler/parser/ast_nodes.py`, `compiler/parser/parser.py`)**:
   Recursive-descent statement parser paired with precedence-climbing expression parsing. Produces an immutable, source-annotated Abstract Syntax Tree (`Program`, `ModuleDecl`, `FnDecl`, `TypeDecl`, `VarDecl`, `AssignStmt`, `IfStmt`, `ForStmt`, `WhileStmt`, `ReturnStmt`, `BinaryExpr`, `UnaryExpr`, `CallExpr`, `MemberExpr`, `IndexExpr`, `ListExpr`, `LiteralExpr`, `IdentifierExpr`).
4. **Semantic Analyzer & Static Type Checker (`compiler/semantic/analyzer.py`)**:
   Hierarchical lexical `SymbolTable` validating variable mutability (`let` vs `mut`), duplicate bindings, undefined identifiers, function arity and parameter types, return path type consistency, custom `type` field validation, and operator type rules.
5. **OBIR Generator (`compiler/ir/obir.py`)**:
   Lowers the typed AST into **OBIR** (OBSTACLE Intermediate Representation) — a typed basic-block 3-address SSA-style instruction stream (`CONST_INT`, `CONST_FLOAT`, `CONST_STR`, `CONST_BOOL`, `ALLOC`, `LOAD`, `STORE`, `ADD`, `SUB`, `MUL`, `DIV`, `CMP_EQ`, `CMP_LTE`, `CMP_LT`, `CMP_GTE`, `CMP_GT`, `BRANCH`, `BRANCH_IF`, `CALL`, `RET`, `TENSOR_OP`).
6. **Runtime & Interpreter (`runtime/interpreter.py`)**:
   Executes validated AST/OBIR modules with lexical activation frames, built-in standard library primitives (`print`, `range`, `len`, `str`, `int`, `float`, `abs`, `min`, `max`, `sum`, `tensor`), and deterministic output capture.
