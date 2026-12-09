# OBSTACLE Language Server Protocol Guide (`LANGUAGE_SERVER_GUIDE.md`)

The **OBSTACLE Language Server** (`Obstacle/lsp/server.py`, launched via `obs lsp`) implements the Language Server Protocol (LSP 3.17) over JSON-RPC 2.0 `stdin`/`stdout` (`Content-Length` framing).

Critically, `ObstacleLanguageServer` does **not** duplicate or approximate compiler logic—it reuses the exact Python `Lexer`, `Parser`, `SemanticAnalyzer`, and `ModuleResolver` from `Obstacle/compiler/`.

---

## 1. Starting the Language Server

```bash
obs lsp --workspace /path/to/project
```

Or invoke directly via Python:

```bash
PYTHONPATH=Obstacle python3 -m cli.obs lsp
```

---

## 2. Supported LSP Capabilities

| LSP Method | Capability | Implementation Details |
| :--- | :--- | :--- |
| `initialize` | Server capabilities & workspace indexing | Recursively indexes `.obs` files in `rootUri` / `rootPath` and advertises incremental sync (`change: 2`). |
| `textDocument/didOpen` | Initial analysis & diagnostics | Runs `Lexer` $\rightarrow$ `Parser` $\rightarrow` `ModuleResolver` $\rightarrow$ `SemanticAnalyzer` and emits `textDocument/publishDiagnostics`. |
| `textDocument/didChange` | Full & range-incremental updates | Applies 0-indexed `range` patches via `_apply_incremental_change` and re-analyzes in real time. |
| `textDocument/publishDiagnostics` | Syntax & semantic error reporting | Reports `Lexer`, `Parse`, and `Semantic` errors with exact 0-indexed line/column spans. Performs partial-AST recovery when the user is mid-keystroke. |
| `textDocument/completion` | Context-aware autocomplete | Supports member completion after `.` (`Point.x`, `Tensor.shape`), type completion after `:` / `->`, and lexical scope completion for variables, functions, types, built-ins, and keywords. |
| `textDocument/hover` | Markdown signature & type hover | Displays fenced ````obstacle```` signatures for functions, composite types, struct fields, `let`/`mut` variables, parameters, and built-ins. |
| `textDocument/definition` | Go to definition | Jumps to function, type, field, parameter, variable, or imported `.obs` module file declarations across the workspace. |
| `textDocument/references` | Find all references | Uses real `Lexer` token streams across all workspace documents to locate all identifier references (with `includeDeclaration` filtering). |
| `textDocument/documentSymbol` | Hierarchical outline | Emits `DocumentSymbol` trees for `module`, `type` (with child fields), `fn` (with child parameters and local variables), and top-level bindings. |
| `textDocument/prepareRename` & `textDocument/rename` | Safe symbol refactoring | Rejects reserved keywords and built-in functions; produces multi-document `WorkspaceEdit` patches across all token-verified reference sites. |
| `workspace/symbol` | Project-wide symbol search | Case-insensitive query across all indexed `.obs` files in the workspace. |

---

## 3. Verifying the Language Server

Run the automated LSP test suite:

```bash
PYTHONPATH=Obstacle python3 -m unittest Obstacle/tests/test_lsp.py -v
```
