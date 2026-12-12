"""
OBSTACLE Language Server Protocol (LSP 3.17) implementation.

Reuses the existing OBSTACLE Python compiler pipeline:
  - compiler.lexer.lexer.Lexer
  - compiler.parser.parser.Parser
  - compiler.semantic.analyzer.SemanticAnalyzer
Supports both JSON-RPC 2.0 over stdio (`obs lsp`) and direct programmatic calls.
"""

from __future__ import annotations
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote, urlparse
from urllib.request import pathname2url

from compiler import __version__
from compiler.diagnostics.errors import ObstacleError
from compiler.lexer.lexer import Lexer
from compiler.lexer.tokens import KEYWORDS, TYPE_KEYWORDS, Token, TokenType
from compiler.parser.ast_nodes import (
    ASTNode,
    AssignStmt,
    AttemptStmt,
    BinaryExpr,
    BreakStmt,
    CallExpr,
    CastExpr,
    ContinueStmt,
    ExprStmt,
    FieldDecl,
    FnDecl,
    ForStmt,
    IdentifierExpr,
    IfStmt,
    ImportDecl,
    IndexExpr,
    ListExpr,
    LoopStmt,
    MatchStmt,
    MemberExpr,
    ModuleDecl,
    Param,
    Program,
    RaiseStmt,
    RangeExpr,
    ReturnStmt,
    TensorExpr,
    TryPropagateExpr,
    TypeDecl,
    UnaryExpr,
    VarDecl,
    WhileStmt,
)
from compiler.parser.parser import Parser
from compiler.semantic.analyzer import SemanticAnalyzer, Symbol


# LSP SymbolKind constants (LSP 3.17)
SYMBOL_KIND_MODULE = 2
SYMBOL_KIND_FIELD = 8
SYMBOL_KIND_FUNCTION = 12
SYMBOL_KIND_VARIABLE = 13
SYMBOL_KIND_CONSTANT = 14
SYMBOL_KIND_STRUCT = 23

# LSP CompletionItemKind constants
COMPLETION_KIND_FUNCTION = 3
COMPLETION_KIND_FIELD = 5
COMPLETION_KIND_VARIABLE = 6
COMPLETION_KIND_CLASS = 7
COMPLETION_KIND_MODULE = 9
COMPLETION_KIND_KEYWORD = 14

BUILTIN_DOCS: Dict[str, Tuple[str, str]] = {
    "show": ("action show(value: Any, ...) -> Unit", "Canonical OBSTACLE output function: formats and prints one or more values to standard output."),
    "print": ("fn print(value: Any, ...) -> Void", "Formats and prints one or more values to standard output (legacy alias for `show`)."),
    "range": ("action range(stop: Int) -> List[Int]", "Generates a list of integers from `0` up to `stop - 1` (or `range(start, stop, step)`)."),
    "len": ("action len(collection: Any) -> Int", "Returns the number of elements in a `List`, `Map`, `Tensor`, or characters in a `Text`/`String`."),
    "str": ("action str(value: Any) -> Text", "Converts any OBSTACLE value into its `Text` representation."),
    "int": ("action int(value: Any) -> Int", "Converts a float, boolean, or numeric string to a 64-bit `Int`."),
    "float": ("action float(value: Any) -> Float64", "Converts an integer, boolean, or numeric string to a 64-bit `Float64`."),
    "bool": ("action bool(value: Any) -> Bool", "Converts a value into a `Bool`."),
    "typeof": ("action typeof(value: Any) -> Text", "Returns the runtime OBSTACLE type name of a value."),
    "abs": ("action abs(x: Float64) -> Float64", "Returns the absolute magnitude of a number."),
    "sqrt": ("action sqrt(x: Float64) -> Float64", "Returns the square root of `x`."),
    "pow": ("action pow(base: Float64, exp: Float64) -> Float64", "Raises `base` to the power `exp`."),
    "floor": ("action floor(x: Float64) -> Int", "Returns the largest integer less than or equal to `x`."),
    "ceil": ("action ceil(x: Float64) -> Int", "Returns the smallest integer greater than or equal to `x`."),
    "round": ("action round(x: Float64) -> Int", "Rounds `x` to the nearest integer."),
    "sum": ("action sum(collection: Any) -> Float64", "Computes the sum of all numeric elements in a `List` or `Tensor`."),
    "min": ("action min(collection: Any) -> Float64", "Returns the minimum element in a `List`, `Tensor`, or pair of numbers."),
    "max": ("action max(collection: Any) -> Float64", "Returns the maximum element in a `List`, `Tensor`, or pair of numbers."),
    "tensor": ("tensor(elements: List[Float64]) -> Tensor", "Constructs a first-class OBSTACLE `Tensor` value from a list literal."),
    "Ok": ("action Ok(value: T) -> Result[T, E]", "Constructs a successful `Result` value."),
    "Err": ("action Err(error: E) -> Result[T, E]", "Constructs a failed `Result` value."),
    "Some": ("action Some(value: T) -> Option[T]", "Constructs a present `Option` value."),
    "None": ("action None() -> Option[T]", "Constructs an empty `Option` value."),
    "is_ok": ("action is_ok(res: Result) -> Bool", "Returns `true` if `res` is an `Ok(...)` result."),
    "is_err": ("action is_err(res: Result) -> Bool", "Returns `true` if `res` is an `Err(...)` result."),
    "is_some": ("action is_some(opt: Option) -> Bool", "Returns `true` if `opt` holds a value (`Some(...)`)."),
    "is_none": ("action is_none(opt: Option) -> Bool", "Returns `true` if `opt` is `None()`."),
    "unwrap": ("action unwrap(val: Result | Option) -> Any", "Extracts the inner value of `Ok`/`Some` or raises an error on `Err`/`None`."),
    "unwrap_or": ("action unwrap_or(val: Result | Option, fallback: Any) -> Any", "Extracts the inner value of `Ok`/`Some`, or returns `fallback`."),
    "assert_eq": ("action assert_eq(actual: Any, expected: Any, message?: Text) -> Unit", "Asserts that `actual == expected`, raising an assertion error otherwise."),
    "assert_true": ("action assert_true(cond: Bool, message?: Text) -> Unit", "Asserts that `cond` is `true`, raising an assertion error otherwise."),
    "text_upper": ("action text_upper(s: Text) -> Text", "Returns an uppercase copy of `s`."),
    "text_lower": ("action text_lower(s: Text) -> Text", "Returns a lowercase copy of `s`."),
    "text_trim": ("action text_trim(s: Text) -> Text", "Strips leading and trailing whitespace from `s`."),
    "text_split": ("action text_split(s: Text, sep: Text) -> List[Text]", "Splits `s` into a list of substrings separated by `sep`."),
    "text_join": ("action text_join(parts: List[Text], sep: Text) -> Text", "Joins `parts` into a single `Text` separated by `sep`."),
    "text_contains": ("action text_contains(s: Text, needle: Text) -> Bool", "Returns `true` if `needle` occurs inside `s`."),
    "text_replace": ("action text_replace(s: Text, old: Text, new: Text) -> Text", "Replaces all occurrences of `old` with `new` in `s`."),
    "text_starts_with": ("action text_starts_with(s: Text, prefix: Text) -> Bool", "Returns `true` if `s` starts with `prefix`."),
    "text_ends_with": ("action text_ends_with(s: Text, suffix: Text) -> Bool", "Returns `true` if `s` ends with `suffix`."),
    "text_slice": ("action text_slice(s: Text, start: Int, end: Int) -> Text", "Extracts a substring slice `[start, end)` from `s`."),
    "list_push": ("action list_push(xs: List[T], item: T) -> List[T]", "Appends `item` to `xs` in place and returns `xs`."),
    "list_pop": ("action list_pop(xs: List[T]) -> T", "Removes and returns the last element of `xs`."),
    "list_slice": ("action list_slice(xs: List[T], start: Int, end: Int) -> List[T]", "Returns a sliced copy of `xs[start..end]`."),
    "list_contains": ("action list_contains(xs: List[T], item: T) -> Bool", "Returns `true` if `item` is present in `xs`."),
    "list_reverse": ("action list_reverse(xs: List[T]) -> List[T]", "Returns a reversed copy of `xs`."),
    "list_sort": ("action list_sort(xs: List[T]) -> List[T]", "Returns a sorted copy of `xs`."),
    "map_new": ("action map_new() -> Map[Text, Any]", "Creates a new empty key-value `Map`."),
    "map_set": ("action map_set(m: Map, key: Text, value: Any) -> Map", "Sets `key` to `value` in `m` and returns `m`."),
    "map_get": ("action map_get(m: Map, key: Text, default?: Any) -> Any", "Looks up `key` in `m`, returning `default` (or `None()`) if missing."),
    "map_has": ("action map_has(m: Map, key: Text) -> Bool", "Returns `true` if `key` exists in `m`."),
    "map_remove": ("action map_remove(m: Map, key: Text) -> Bool", "Removes `key` from `m` and returns whether it existed."),
    "map_keys": ("action map_keys(m: Map) -> List[Text]", "Returns all keys stored in `m`."),
    "map_values": ("action map_values(m: Map) -> List[Any]", "Returns all values stored in `m`."),
    "json_stringify": ("action json_stringify(value: Any) -> Text", "Serializes an OBSTACLE value (list, map, record, primitive) to JSON `Text`."),
    "json_parse": ("action json_parse(text: Text) -> Result[Any, Text]", "Parses JSON `Text`, returning `Ok(value)` or `Err(message)`."),
    "io_read_text": ("action io_read_text(path: Text) -> Result[Text, Text]", "Reads a UTF-8 file from disk and returns `Ok(content)` or `Err(message)`."),
    "io_write_text": ("action io_write_text(path: Text, content: Text) -> Result[Bool, Text]", "Writes UTF-8 `Text` to a file and returns `Ok(true)` or `Err(message)`."),
    "io_exists": ("action io_exists(path: Text) -> Bool", "Returns `true` if a file or directory exists at `path`."),
}

TYPE_DOCS: Dict[str, str] = {
    "Int": "64-bit signed integer primitive type.",
    "Int8": "8-bit signed integer type.",
    "Int16": "16-bit signed integer type.",
    "Int32": "32-bit signed integer type.",
    "Int64": "64-bit signed integer type.",
    "UInt8": "8-bit unsigned integer type.",
    "UInt16": "16-bit unsigned integer type.",
    "UInt32": "32-bit unsigned integer type.",
    "UInt64": "64-bit unsigned integer type.",
    "Float": "64-bit IEEE-754 floating-point type (alias for `Float64`).",
    "Float16": "16-bit half-precision floating-point type.",
    "Float32": "32-bit single-precision IEEE-754 floating-point type.",
    "Float64": "64-bit double-precision IEEE-754 floating-point type.",
    "Bool": "Logical boolean primitive type (`true` or `false`).",
    "Text": "Canonical OBSTACLE immutable UTF-8 text string type.",
    "String": "Immutable UTF-8 string primitive type (alias for `Text`).",
    "Unit": "Canonical OBSTACLE empty/unit return type for actions that return no value.",
    "Void": "Empty return type (v0.1 alias for `Unit`).",
    "List": "Homogeneous dynamic list type `List[T]`.",
    "Map": "Key-value associative map type `Map[K, V]`.",
    "Option": "Optional value wrapper `Option[T]` (`Some(value)` or `None()`).",
    "Result": "Recoverable error wrapper `Result[T, E]` (`Ok(value)` or `Err(error)`).",
    "Range": "Integer sequence produced by `start..end` (exclusive) or `start..=end` (inclusive).",
    "Error": "Structured runtime error value caught by `rescue err:`.",
    "Tensor": "First-class multi-dimensional numerical array supporting element-wise arithmetic and `@` dot/matrix product.",
}

KEYWORD_DOCS: Dict[str, str] = {
    "module": "Declares the top-level OBSTACLE module identifier (`module Name`).",
    "import": "Imports declarations from another `.obs` module file (`import math_utils` or `import std.text as text`).",
    "action": "Canonical OBSTACLE function declaration (`action name(param: Type = default) -> ReturnType:`).",
    "store": "Declares an immutable variable binding (`store name: Type = expr` or `store name = expr`).",
    "change": "Declares or mutates a mutable variable (`change count = 0`, `change count = count + 1`).",
    "seal": "Declares a compile-time constant (`seal MAX_LEVEL = 99`).",
    "data": "Canonical OBSTACLE composite record/data type declaration (`data Player:`).",
    "when": "Canonical OBSTACLE conditional branch (`when condition:`).",
    "otherwise": "Canonical OBSTACLE fallback branch (`otherwise when cond:` or `otherwise:`).",
    "loop": "Repeats a block either infinitely (`loop:`) or a fixed count (`loop 5:`). Exit with `break`.",
    "break": "Exits the innermost enclosing `for`, `while`, or `loop` immediately.",
    "continue": "Skips the rest of the current loop iteration and advances to the next one.",
    "match": "Pattern-matching branch statement (`match value:` with `pattern =>` or `pattern:` arms and `_` wildcard).",
    "attempt": "Begins a guarded block whose runtime errors can be caught by `rescue` and cleaned up in `ensure`.",
    "rescue": "Catches runtime errors raised inside the preceding `attempt:` block (`rescue err:`).",
    "ensure": "Cleanup block that always runs after `attempt:` / `rescue:`, whether an error occurred or not.",
    "raise": "Raises a recoverable runtime error (`raise \"message\"`) caught by enclosing `attempt`/`rescue`.",
    "as": "Explicit type conversion operator (`value as Float64`, `score as Text`).",
    "fn": "Declares a statically typed function (`fn name(param: Type) -> ReturnType:`) — v0.1 syntax.",
    "let": "Declares an immutable variable binding (`let name: Type = expr`) — v0.1 syntax.",
    "mut": "Declares a mutable variable binding (`mut name: Type = expr`) — v0.1 syntax.",
    "type": "Declares a composite record type with named typed fields.",
    "struct": "Declares a composite structure type with named typed fields.",
    "if": "Conditional execution branch (`if condition:`).",
    "elif": "Else-if conditional branch (`elif condition:`).",
    "else": "Fallback conditional branch (`else:`).",
    "for": "Loop over a `List[T]`, `Range`, `Text`, `Tensor`, or `range(...)` sequence (`for i in 1..=5:`).",
    "while": "Condition-controlled loop (`while condition:`).",
    "return": "Exits the enclosing function and returns a value matching its declared return type.",
}


def path_to_uri(path: str | Path) -> str:
    resolved = str(Path(path).resolve())
    url_path = pathname2url(resolved)
    if url_path.startswith("///"):
        return f"file:{url_path}"
    return f"file://{url_path}"


def uri_to_path(uri: str) -> str:
    if uri.startswith("file://"):
        parsed = urlparse(uri)
        return unquote(parsed.path)
    return uri


def make_lsp_range(line_1based: int, col_1based: int, length: int = 1) -> dict:
    line0 = max(0, line_1based - 1)
    col0 = max(0, col_1based - 1)
    return {
        "start": {"line": line0, "character": col0},
        "end": {"line": line0, "character": col0 + max(1, length)},
    }


@dataclass
class DocumentAnalysis:
    uri: str
    filename: str
    version: int
    source: str
    tokens: List[Token] = field(default_factory=list)
    ast: Optional[Program] = None
    symbols: List[Symbol] = field(default_factory=list)
    diagnostics: List[dict] = field(default_factory=list)
    # Retain last good AST & symbols when user is mid-keystroke with a syntax error
    last_valid_ast: Optional[Program] = None
    last_valid_symbols: List[Symbol] = field(default_factory=list)


class ObstacleLanguageServer:
    """
    Production Language Server for OBSTACLE (.obs).
    Maintains in-memory workspace document state, supports incremental updates,
    and reuses the Python Lexer, Parser, and SemanticAnalyzer.
    """

    def __init__(self, workspace_root: Optional[str] = None) -> None:
        self.workspace_root: Optional[str] = workspace_root
        self.documents: Dict[str, DocumentAnalysis] = {}
        self.published_notifications: List[dict] = []
        self.shutdown_requested: bool = False

    # -------------------------------------------------------------------------
    # JSON-RPC Dispatcher
    # -------------------------------------------------------------------------

    def handle_message(self, message: dict) -> Optional[dict]:
        """Handles a single JSON-RPC 2.0 request or notification."""
        method = message.get("method")
        msg_id = message.get("id")
        params = message.get("params") or {}

        try:
            if method == "initialize":
                result = self.on_initialize(params)
                return self._response(msg_id, result)
            if method == "initialized":
                return None
            if method == "shutdown":
                self.shutdown_requested = True
                return self._response(msg_id, None)
            if method == "exit":
                return None

            # Document Lifecycle Notifications
            if method == "textDocument/didOpen":
                self.on_did_open(params)
                return None
            if method == "textDocument/didChange":
                self.on_did_change(params)
                return None
            if method == "textDocument/didSave":
                self.on_did_save(params)
                return None
            if method == "textDocument/didClose":
                self.on_did_close(params)
                return None

            # Language Intelligence Requests
            if method == "textDocument/completion":
                return self._response(msg_id, self.on_completion(params))
            if method == "textDocument/hover":
                return self._response(msg_id, self.on_hover(params))
            if method == "textDocument/definition":
                return self._response(msg_id, self.on_definition(params))
            if method == "textDocument/references":
                return self._response(msg_id, self.on_references(params))
            if method == "textDocument/documentSymbol":
                return self._response(msg_id, self.on_document_symbol(params))
            if method == "textDocument/prepareRename":
                return self._response(msg_id, self.on_prepare_rename(params))
            if method == "textDocument/rename":
                return self._response(msg_id, self.on_rename(params))
            if method == "workspace/symbol":
                return self._response(msg_id, self.on_workspace_symbol(params))

            if msg_id is not None:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                }
            return None
        except ValueError as err:
            if msg_id is not None:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32602, "message": str(err)},
                }
            return None
        except Exception as exc:
            if msg_id is not None:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32603, "message": f"Internal LSP error: {exc}"},
                }
            return None

    @staticmethod
    def _response(msg_id: Any, result: Any) -> dict:
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    # -------------------------------------------------------------------------
    # Initialization & Workspace Discovery
    # -------------------------------------------------------------------------

    def on_initialize(self, params: dict) -> dict:
        root_uri = params.get("rootUri")
        root_path = params.get("rootPath")
        if root_uri:
            self.workspace_root = uri_to_path(root_uri)
        elif root_path:
            self.workspace_root = root_path

        if self.workspace_root and os.path.isdir(self.workspace_root):
            self._index_workspace_files(self.workspace_root)

        return {
            "capabilities": {
                "textDocumentSync": {
                    "openClose": True,
                    "change": 2,  # TextDocumentSyncKind.Incremental (also accepts Full)
                    "save": {"includeText": True},
                },
                "completionProvider": {
                    "triggerCharacters": [".", ":", ">"],
                    "resolveProvider": False,
                },
                "hoverProvider": True,
                "definitionProvider": True,
                "referencesProvider": True,
                "documentSymbolProvider": True,
                "renameProvider": {"prepareProvider": True},
                "workspaceSymbolProvider": True,
            },
            "serverInfo": {
                "name": "obstacle-lsp",
                "version": __version__,
            },
        }

    def _index_workspace_files(self, root_dir: str) -> None:
        root_path = Path(root_dir)
        for obs_path in sorted(root_path.rglob("*.obs")):
            if any(part.startswith(".") or part in ("node_modules", "__pycache__", "dist") for part in obs_path.parts):
                continue
            uri = path_to_uri(obs_path)
            if uri not in self.documents:
                try:
                    content = obs_path.read_text(encoding="utf-8")
                    self._analyze_and_store(uri, content, version=0, publish=False)
                except Exception:
                    pass

    # -------------------------------------------------------------------------
    # Document Sync & Incremental Updates
    # -------------------------------------------------------------------------

    def on_did_open(self, params: dict) -> None:
        doc = params.get("textDocument") or {}
        uri = doc.get("uri", "")
        text = doc.get("text", "")
        version = int(doc.get("version", 1))
        self._analyze_and_store(uri, text, version=version, publish=True)

    def on_did_change(self, params: dict) -> None:
        doc = params.get("textDocument") or {}
        uri = doc.get("uri", "")
        version = int(doc.get("version", 1))
        changes = params.get("contentChanges") or []

        existing = self.documents.get(uri)
        current_text = existing.source if existing else ""

        for change in changes:
            if "range" in change and change["range"] is not None:
                current_text = self._apply_incremental_change(
                    current_text,
                    change["range"],
                    change.get("text", ""),
                )
            else:
                current_text = change.get("text", "")

        self._analyze_and_store(uri, current_text, version=version, publish=True)

    def on_did_save(self, params: dict) -> None:
        doc = params.get("textDocument") or {}
        uri = doc.get("uri", "")
        text = params.get("text")
        if text is None and uri in self.documents:
            text = self.documents[uri].source
        elif text is None:
            path = uri_to_path(uri)
            if os.path.isfile(path):
                text = Path(path).read_text(encoding="utf-8")
            else:
                text = ""
        version = self.documents[uri].version if uri in self.documents else 1
        self._analyze_and_store(uri, text, version=version, publish=True)

    def on_did_close(self, params: dict) -> None:
        doc = params.get("textDocument") or {}
        uri = doc.get("uri", "")
        self.documents.pop(uri, None)

    @staticmethod
    def _apply_incremental_change(source: str, lsp_range: dict, new_text: str) -> str:
        """Applies a 0-indexed LSP range replacement to `source`."""
        lines = source.splitlines(keepends=True)
        if not lines:
            return new_text

        start = lsp_range["start"]
        end = lsp_range["end"]
        start_line = int(start["line"])
        start_char = int(start["character"])
        end_line = int(end["line"])
        end_char = int(end["character"])

        def offset_at(line_idx: int, char_idx: int) -> int:
            if line_idx <= 0:
                line_content = lines[0] if lines else ""
                return min(char_idx, len(line_content))
            if line_idx >= len(lines):
                return len(source)
            prefix_len = sum(len(lines[i]) for i in range(line_idx))
            return prefix_len + min(char_idx, len(lines[line_idx]))

        start_offset = offset_at(start_line, start_char)
        end_offset = offset_at(end_line, end_char)
        return source[:start_offset] + new_text + source[end_offset:]

    # -------------------------------------------------------------------------
    # Compiler-Backed Analysis & Diagnostics
    # -------------------------------------------------------------------------

    def _analyze_and_store(self, uri: str, source: str, version: int, publish: bool = True) -> DocumentAnalysis:
        filepath = uri_to_path(uri)
        filename = os.path.basename(filepath) if filepath else "<document>"
        prev = self.documents.get(uri)

        analysis = DocumentAnalysis(
            uri=uri,
            filename=filename,
            version=version,
            source=source,
            last_valid_ast=prev.last_valid_ast if prev else None,
            last_valid_symbols=list(prev.last_valid_symbols) if prev else [],
        )

        # 1. Lexer
        try:
            lexer = Lexer(source, filename=filename)
            tokens = lexer.tokenize()
            analysis.tokens = tokens
        except ObstacleError as err:
            analysis.diagnostics.append(self._error_to_lsp_diagnostic(err, source))
            self.documents[uri] = analysis
            if publish:
                self._publish_diagnostics(uri, version, analysis.diagnostics)
            return analysis

        # 2. Parser
        try:
            parser = Parser(tokens, source=source, filename=filename)
            ast = parser.parse()
            analysis.ast = ast
            analysis.last_valid_ast = ast
        except ObstacleError as err:
            analysis.diagnostics.append(self._error_to_lsp_diagnostic(err, source))
            # Recover partial AST and symbols by replacing the incomplete offending line with a blank line
            self._recover_partial_symbols(source, err.line, filename, filepath, analysis)
            self.documents[uri] = analysis
            if publish:
                self._publish_diagnostics(uri, version, analysis.diagnostics)
            return analysis

        # 3. Semantic Analysis (including imported symbols if imports are present)
        try:
            analyzer = SemanticAnalyzer(source=source, filename=filename)
            self._prepopulate_imported_symbols(ast, filepath, analyzer)
            symbols = analyzer.analyze(ast)
            analysis.symbols = symbols
            analysis.last_valid_symbols = symbols
        except ObstacleError as err:
            analysis.diagnostics.append(self._error_to_lsp_diagnostic(err, source))
            # Even if semantic analysis fails partway, keep recorded symbols so far
            analysis.symbols = list(analyzer.recorded_symbols)
            if not analysis.last_valid_symbols:
                analysis.last_valid_symbols = list(analyzer.recorded_symbols)

        self.documents[uri] = analysis
        if publish:
            self._publish_diagnostics(uri, version, analysis.diagnostics)
        return analysis

    def _recover_partial_symbols(
        self,
        source: str,
        error_line1: int,
        filename: str,
        filepath: str,
        analysis: DocumentAnalysis,
    ) -> None:
        lines = source.replace("\r\n", "\n").split("\n")
        if not (1 <= error_line1 <= len(lines)):
            return
        patched_lines = list(lines)
        patched_lines[error_line1 - 1] = ""
        patched_source = "\n".join(patched_lines)
        try:
            rec_tokens = Lexer(patched_source, filename=filename).tokenize()
            rec_ast = Parser(rec_tokens, source=patched_source, filename=filename).parse()
            analysis.last_valid_ast = rec_ast
            rec_analyzer = SemanticAnalyzer(source=patched_source, filename=filename)
            self._prepopulate_imported_symbols(rec_ast, filepath, rec_analyzer)
            rec_symbols = rec_analyzer.analyze(rec_ast)
            analysis.last_valid_symbols = rec_symbols
        except Exception:
            pass

    def _prepopulate_imported_symbols(
        self,
        ast: Program,
        current_filepath: str,
        analyzer: SemanticAnalyzer,
    ) -> None:
        """If the program contains ImportDecl nodes, resolves imported files and registers their exported symbols."""
        imports = [s for s in ast.statements if isinstance(s, ImportDecl)]
        if not imports:
            return

        try:
            from compiler.modules.resolver import ModuleResolver
        except ImportError:
            return

        base_dir = os.path.dirname(current_filepath) if current_filepath and os.path.isabs(current_filepath) else (self.workspace_root or os.getcwd())
        resolver = ModuleResolver(search_paths=[base_dir])
        # Build in-memory overrides from open LSP documents
        overrides: Dict[str, str] = {}
        for doc_uri, doc_state in self.documents.items():
            p = uri_to_path(doc_uri)
            if p:
                overrides[str(Path(p).resolve())] = doc_state.source

        resolved_units = resolver.resolve_program_imports(
            ast=ast,
            current_file=current_filepath or os.path.join(base_dir, "<memory>.obs"),
            source_overrides=overrides,
        )
        for unit in resolved_units:
            for sym in unit.exported_symbols:
                if not analyzer.global_scope.resolve_local(sym.name):
                    analyzer.global_scope.define(sym)
                    analyzer.recorded_symbols.append(sym)

    @staticmethod
    def _error_to_lsp_diagnostic(err: ObstacleError, source: str) -> dict:
        lines = source.replace("\r\n", "\n").split("\n")
        line_text = lines[err.line - 1] if 1 <= err.line <= len(lines) else ""
        # Compute token span starting at err.column
        col0 = max(0, err.column - 1)
        span_len = 1
        if col0 < len(line_text):
            rest = line_text[col0:]
            ident_chars = []
            for ch in rest:
                if ch.isalnum() or ch == "_":
                    ident_chars.append(ch)
                else:
                    break
            span_len = max(1, len(ident_chars))

        msg = err.message
        if getattr(err, "suggestion", None):
            msg = f"{msg}\nHint: {err.suggestion}"

        return {
            "range": make_lsp_range(err.line, err.column, span_len),
            "severity": 1,  # DiagnosticSeverity.Error
            "code": err.stage,
            "source": "obstacle-lsp",
            "message": msg,
        }

    def _publish_diagnostics(self, uri: str, version: int, diagnostics: List[dict]) -> None:
        notification = {
            "jsonrpc": "2.0",
            "method": "textDocument/publishDiagnostics",
            "params": {
                "uri": uri,
                "version": version,
                "diagnostics": diagnostics,
            },
        }
        self.published_notifications.append(notification)

    # -------------------------------------------------------------------------
    # Position & Token Lookup Helpers
    # -------------------------------------------------------------------------

    def _get_doc(self, uri: str) -> Optional[DocumentAnalysis]:
        if uri in self.documents:
            return self.documents[uri]
        path = uri_to_path(uri)
        if os.path.isfile(path):
            content = Path(path).read_text(encoding="utf-8")
            return self._analyze_and_store(uri, content, version=0, publish=False)
        return None

    @staticmethod
    def _word_at_position(source: str, line0: int, char0: int) -> Tuple[str, int, int]:
        """Returns (word, start_col_1based, length) at 0-indexed (line0, char0)."""
        lines = source.replace("\r\n", "\n").split("\n")
        if not (0 <= line0 < len(lines)):
            return ("", 1, 0)
        line_str = lines[line0]
        if not line_str:
            return ("", 1, 0)

        idx = min(max(0, char0), len(line_str))
        # If cursor is right at the end of an identifier, step back 1 char
        if idx == len(line_str) or (not (line_str[idx].isalnum() or line_str[idx] == "_") and idx > 0 and (line_str[idx - 1].isalnum() or line_str[idx - 1] == "_")):
            idx -= 1

        if idx < 0 or idx >= len(line_str) or not (line_str[idx].isalnum() or line_str[idx] == "_"):
            return ("", char0 + 1, 0)

        start = idx
        while start > 0 and (line_str[start - 1].isalnum() or line_str[start - 1] == "_"):
            start -= 1
        end = idx
        while end < len(line_str) and (line_str[end].isalnum() or line_str[end] == "_"):
            end += 1

        word = line_str[start:end]
        return (word, start + 1, end - start)

    # -------------------------------------------------------------------------
    # Autocomplete (textDocument/completion)
    # -------------------------------------------------------------------------

    def on_completion(self, params: dict) -> dict:
        doc_id = params.get("textDocument") or {}
        pos = params.get("position") or {}
        uri = doc_id.get("uri", "")
        line0 = int(pos.get("line", 0))
        char0 = int(pos.get("character", 0))

        doc = self._get_doc(uri)
        if doc is None:
            return {"isIncomplete": False, "items": []}

        lines = doc.source.replace("\r\n", "\n").split("\n")
        line_prefix = lines[line0][:char0] if 0 <= line0 < len(lines) else ""
        active_symbols = doc.symbols if doc.symbols else doc.last_valid_symbols

        # Case 1: Member access completion after `<ident>.`
        stripped_prefix = line_prefix.rstrip()
        if "." in stripped_prefix:
            before_dot = stripped_prefix.rsplit(".", 1)[0].strip()
            receiver_ident = ""
            for ch in reversed(before_dot):
                if ch.isalnum() or ch == "_":
                    receiver_ident = ch + receiver_ident
                else:
                    break
            if receiver_ident:
                member_items = self._complete_members(receiver_ident, active_symbols)
                if member_items:
                    return {"isIncomplete": False, "items": member_items}

        # Case 2: Type annotation completion after `:` or `->`
        is_type_context = False
        before_word = stripped_prefix.rstrip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_ ")
        block_headers = (
            "if ", "elif ", "else", "when ", "otherwise", "for ", "while ", "loop",
            "match ", "attempt", "rescue", "ensure", "fn ", "action ", "type ", "struct ", "data ",
        )
        if before_word.endswith("->") or (before_word.endswith(":") and not stripped_prefix.lstrip().startswith(block_headers)):
            is_type_context = True

        items: List[dict] = []
        seen_labels: set[str] = set()

        def add_item(label: str, kind: int, detail: str, doc_text: str, insert_text: Optional[str] = None) -> None:
            if label in seen_labels:
                return
            seen_labels.add(label)
            entry: dict = {
                "label": label,
                "kind": kind,
                "detail": detail,
                "documentation": {"kind": "markdown", "value": doc_text},
            }
            if insert_text:
                entry["insertText"] = insert_text
            items.append(entry)

        # User-defined types & primitive types
        for sym in active_symbols:
            if sym.kind == "type":
                fields_sig = ", ".join(f"{k}: {v}" for k, v in sym.fields.items())
                add_item(
                    sym.name,
                    COMPLETION_KIND_CLASS,
                    f"type {sym.name}({fields_sig})",
                    f"Custom type `{sym.name}` defined at line {sym.line}.",
                )

        for t_name in sorted(TYPE_KEYWORDS):
            add_item(
                t_name,
                COMPLETION_KIND_CLASS,
                f"Type {t_name}",
                TYPE_DOCS.get(t_name, f"OBSTACLE built-in type `{t_name}`."),
            )

        if is_type_context:
            return {"isIncomplete": False, "items": items}

        # User functions, variables, parameters
        for sym in active_symbols:
            if sym.kind == "function":
                params_str = ", ".join(sym.param_types)
                add_item(
                    sym.name,
                    COMPLETION_KIND_FUNCTION,
                    f"fn {sym.name}({params_str}) -> {sym.type_name}",
                    f"Function `{sym.name}` returning `{sym.type_name}` (line {sym.line}).",
                )
            elif sym.kind in ("variable", "parameter"):
                mut_kw = "mut" if sym.mutable else ("param" if sym.kind == "parameter" else "let")
                add_item(
                    sym.name,
                    COMPLETION_KIND_VARIABLE,
                    f"({mut_kw}) {sym.name}: {sym.type_name}",
                    f"`{mut_kw} {sym.name}: {sym.type_name}` in scope `{sym.scope_name}` (line {sym.line}).",
                )

        # Built-in functions
        for b_name, (b_sig, b_doc) in BUILTIN_DOCS.items():
            add_item(b_name, COMPLETION_KIND_FUNCTION, b_sig, b_doc)

        # Language keywords
        for kw in sorted(KEYWORDS.keys()):
            add_item(
                kw,
                COMPLETION_KIND_KEYWORD,
                f"keyword {kw}",
                KEYWORD_DOCS.get(kw, f"OBSTACLE keyword `{kw}`."),
            )

        return {"isIncomplete": False, "items": items}

    def _complete_members(self, receiver_name: str, symbols: List[Symbol]) -> List[dict]:
        var_sym = next((s for s in reversed(symbols) if s.name == receiver_name and s.kind in ("variable", "parameter")), None)
        if var_sym is None:
            return []

        if var_sym.type_name == "Tensor":
            return [
                {
                    "label": "shape",
                    "kind": COMPLETION_KIND_FIELD,
                    "detail": "(property) Tensor.shape: List[Int]",
                    "documentation": {"kind": "markdown", "value": "Dimensions of the tensor."},
                },
                {
                    "label": "size",
                    "kind": COMPLETION_KIND_FIELD,
                    "detail": "(property) Tensor.size: Int",
                    "documentation": {"kind": "markdown", "value": "Total number of scalar elements in the tensor."},
                },
                {
                    "label": "ndim",
                    "kind": COMPLETION_KIND_FIELD,
                    "detail": "(property) Tensor.ndim: Int",
                    "documentation": {"kind": "markdown", "value": "Number of tensor dimensions (rank)."},
                },
            ]

        type_sym = next((s for s in symbols if s.kind == "type" and s.name == var_sym.type_name), None)
        if type_sym is None:
            return []

        items: List[dict] = []
        for field_name, field_type in type_sym.fields.items():
            items.append(
                {
                    "label": field_name,
                    "kind": COMPLETION_KIND_FIELD,
                    "detail": f"(field) {type_sym.name}.{field_name}: {field_type}",
                    "documentation": {
                        "kind": "markdown",
                        "value": f"Field `{field_name}: {field_type}` of type `{type_sym.name}`.",
                    },
                }
            )
        return items

    # -------------------------------------------------------------------------
    # Hover Documentation (textDocument/hover)
    # -------------------------------------------------------------------------

    def on_hover(self, params: dict) -> Optional[dict]:
        doc_id = params.get("textDocument") or {}
        pos = params.get("position") or {}
        uri = doc_id.get("uri", "")
        line0 = int(pos.get("line", 0))
        char0 = int(pos.get("character", 0))

        doc = self._get_doc(uri)
        if doc is None:
            return None

        word, start_col1, length = self._word_at_position(doc.source, line0, char0)
        if not word:
            return None

        hover_range = make_lsp_range(line0 + 1, start_col1, length)
        active_symbols = doc.symbols if doc.symbols else doc.last_valid_symbols
        active_ast = doc.ast if doc.ast else doc.last_valid_ast

        source_lines = doc.source.replace("\r\n", "\n").split("\n")

        def line_keyword(line_num: int, fallback: str) -> str:
            if 1 <= line_num <= len(source_lines):
                stripped = source_lines[line_num - 1].lstrip()
                first = stripped.split(" ", 1)[0].split("(", 1)[0].rstrip(":")
                if first in ("action", "fn", "data", "type", "struct", "store", "change", "seal", "let", "mut"):
                    return first
            return fallback

        # Check if hovering a function declaration or call in AST for full param names
        if active_ast:
            for stmt in active_ast.statements:
                if isinstance(stmt, FnDecl) and stmt.name == word:
                    params_sig = ", ".join(
                        f"{p.name}: {p.type_annotation or 'Any'}" + (" = ..." if getattr(p, "default_value", None) is not None else "")
                        for p in stmt.params
                    )
                    kw = line_keyword(stmt.line, "fn")
                    ret = stmt.return_type or "Unit"
                    md = f"```obstacle\n{kw} {stmt.name}({params_sig}) -> {ret}\n```\nUser-defined function in `{doc.filename}` (line {stmt.line})."
                    return {"contents": {"kind": "markdown", "value": md}, "range": hover_range}
                if isinstance(stmt, TypeDecl) and stmt.name == word:
                    fields_block = "\n".join(f"    {f.name}: {f.type_annotation}" for f in stmt.fields)
                    kw = line_keyword(stmt.line, "type")
                    md = f"```obstacle\n{kw} {stmt.name}:\n{fields_block}\n```\nCustom composite type in `{doc.filename}` (line {stmt.line})."
                    return {"contents": {"kind": "markdown", "value": md}, "range": hover_range}

        # Check user symbols (variables, parameters, imported functions/types, fields)
        sym = next((s for s in reversed(active_symbols) if s.name == word and s.kind != "builtin"), None)
        if sym is not None:
            if sym.kind == "function":
                params_str = ", ".join(sym.param_types)
                kw = line_keyword(sym.line, "fn")
                md = f"```obstacle\n{kw} {sym.name}({params_str}) -> {sym.type_name}\n```\nFunction symbol in scope `{sym.scope_name}` (line {sym.line})."
            elif sym.kind == "type":
                fields_block = "\n".join(f"    {k}: {v}" for k, v in sym.fields.items())
                kw = line_keyword(sym.line, "type")
                md = f"```obstacle\n{kw} {sym.name}:\n{fields_block}\n```\nType definition (line {sym.line})."
            elif sym.kind == "parameter":
                md = f"```obstacle\n(parameter) {sym.name}: {sym.type_name}\n```\nParameter in `{sym.scope_name}` (line {sym.line})."
            else:
                default_kw = "seal" if getattr(sym, "is_const", False) else ("mut" if sym.mutable else "let")
                kw = line_keyword(sym.line, default_kw)
                kind_label = "Constant" if (kw == "seal" or getattr(sym, "is_const", False)) else ("Mutable" if sym.mutable else "Immutable")
                md = f"```obstacle\n{kw} {sym.name}: {sym.type_name}\n```\n{kind_label} binding in `{sym.scope_name}` (line {sym.line})."
            return {"contents": {"kind": "markdown", "value": md}, "range": hover_range}

        # Check struct field hover
        for s in active_symbols:
            if s.kind == "type" and word in s.fields:
                f_type = s.fields[word]
                md = f"```obstacle\n(field) {s.name}.{word}: {f_type}\n```\nField of `{s.name}`."
                return {"contents": {"kind": "markdown", "value": md}, "range": hover_range}

        # Built-in functions
        if word in BUILTIN_DOCS:
            sig, desc = BUILTIN_DOCS[word]
            md = f"```obstacle\n{sig}\n```\n{desc}"
            return {"contents": {"kind": "markdown", "value": md}, "range": hover_range}

        # Built-in types
        if word in TYPE_DOCS:
            md = f"```obstacle\ntype {word}\n```\n{TYPE_DOCS[word]}"
            return {"contents": {"kind": "markdown", "value": md}, "range": hover_range}

        # Keywords
        if word in KEYWORD_DOCS:
            md = f"**`{word}`** — {KEYWORD_DOCS[word]}"
            return {"contents": {"kind": "markdown", "value": md}, "range": hover_range}

        return None

    # -------------------------------------------------------------------------
    # Go to Definition (textDocument/definition)
    # -------------------------------------------------------------------------

    def on_definition(self, params: dict) -> Optional[dict]:
        doc_id = params.get("textDocument") or {}
        pos = params.get("position") or {}
        uri = doc_id.get("uri", "")
        line0 = int(pos.get("line", 0))
        char0 = int(pos.get("character", 0))

        doc = self._get_doc(uri)
        if doc is None:
            return None

        word, _, _ = self._word_at_position(doc.source, line0, char0)
        if not word:
            return None

        # 1. Check if cursor is on an `import <mod>` statement -> jump to imported file
        active_ast = doc.ast if doc.ast else doc.last_valid_ast
        if active_ast:
            for stmt in active_ast.statements:
                if isinstance(stmt, ImportDecl) and stmt.line == line0 + 1:
                    target_path = self._resolve_import_path(uri, stmt.module_path)
                    if target_path:
                        return {
                            "uri": path_to_uri(target_path),
                            "range": make_lsp_range(1, 1, 1),
                        }

        # 2. Search in current document's AST / symbols first
        loc = self._find_definition_in_doc(doc, word, line0 + 1)
        if loc is not None:
            return loc

        # 3. Search across imported / workspace documents
        for other_uri, other_doc in self.documents.items():
            if other_uri == uri:
                continue
            loc = self._find_definition_in_doc(other_doc, word, None)
            if loc is not None:
                return loc

        return None

    def _resolve_import_path(self, current_uri: str, module_path: str) -> Optional[str]:
        from compiler.modules.resolver import ModuleResolver

        curr_path = uri_to_path(current_uri)
        base_dir = os.path.dirname(curr_path) if curr_path and os.path.isabs(curr_path) else (self.workspace_root or os.getcwd())
        resolver = ModuleResolver(search_paths=[base_dir])
        return resolver.find_module_file(module_path, base_dir)

    def _find_definition_in_doc(
        self,
        doc: DocumentAnalysis,
        name: str,
        cursor_line1: Optional[int],
    ) -> Optional[dict]:
        active_ast = doc.ast if doc.ast else doc.last_valid_ast
        if active_ast:
            # Check functions, types, fields, parameters, and local/global variables in AST
            found = self._search_ast_for_definition(active_ast, name, doc.source, cursor_line1)
            if found is not None:
                def_line, def_col = found
                return {
                    "uri": doc.uri,
                    "range": make_lsp_range(def_line, def_col, len(name)),
                }

        active_symbols = doc.symbols if doc.symbols else doc.last_valid_symbols
        for sym in active_symbols:
            if sym.name == name and sym.kind != "builtin" and sym.line > 0:
                col1 = self._find_identifier_col_on_line(doc.source, sym.line, name, sym.column)
                return {
                    "uri": doc.uri,
                    "range": make_lsp_range(sym.line, col1, len(name)),
                }
        return None

    def _search_ast_for_definition(
        self,
        program: Program,
        name: str,
        source: str,
        cursor_line1: Optional[int],
    ) -> Optional[Tuple[int, int]]:
        if program.module_decl and program.module_decl.name == name:
            col = self._find_identifier_col_on_line(source, program.module_decl.line, name, program.module_decl.column)
            return (program.module_decl.line, col)

        # First check if cursor is inside a specific function so parameters/locals shadow globals
        if cursor_line1 is not None:
            for stmt in program.statements:
                if isinstance(stmt, FnDecl):
                    fn_end_line = self._max_line_in_nodes(stmt.body, stmt.line)
                    if stmt.line <= cursor_line1 <= fn_end_line:
                        for p in stmt.params:
                            if p.name == name:
                                return (p.line, p.column)
                        local_hit = self._search_block_for_var_def(stmt.body, name, source)
                        if local_hit is not None:
                            return local_hit

        # Check top-level declarations
        for stmt in program.statements:
            if isinstance(stmt, FnDecl) and stmt.name == name:
                col = self._find_identifier_col_on_line(source, stmt.line, name, stmt.column)
                return (stmt.line, col)
            if isinstance(stmt, TypeDecl):
                if stmt.name == name:
                    col = self._find_identifier_col_on_line(source, stmt.line, name, stmt.column)
                    return (stmt.line, col)
                for f in stmt.fields:
                    if f.name == name:
                        return (f.line, f.column)
            if isinstance(stmt, VarDecl) and stmt.name == name:
                col = self._find_identifier_col_on_line(source, stmt.line, name, stmt.column)
                return (stmt.line, col)

        # Also check loop variables or inner declarations anywhere in the file
        return self._search_block_for_var_def(program.statements, name, source)

    def _search_block_for_var_def(
        self,
        stmts: List[ASTNode],
        name: str,
        source: str,
    ) -> Optional[Tuple[int, int]]:
        for stmt in stmts:
            if isinstance(stmt, VarDecl) and stmt.name == name:
                col = self._find_identifier_col_on_line(source, stmt.line, name, stmt.column)
                return (stmt.line, col)
            if isinstance(stmt, ForStmt):
                if stmt.iterator_name == name:
                    col = self._find_identifier_col_on_line(source, stmt.line, name, stmt.column)
                    return (stmt.line, col)
                sub = self._search_block_for_var_def(stmt.body, name, source)
                if sub:
                    return sub
            if isinstance(stmt, IfStmt):
                for b in stmt.branches:
                    sub = self._search_block_for_var_def(b.body, name, source)
                    if sub:
                        return sub
                if stmt.else_body:
                    sub = self._search_block_for_var_def(stmt.else_body, name, source)
                    if sub:
                        return sub
            if isinstance(stmt, (WhileStmt, LoopStmt)):
                sub = self._search_block_for_var_def(stmt.body, name, source)
                if sub:
                    return sub
            if isinstance(stmt, MatchStmt):
                for arm in stmt.arms:
                    sub = self._search_block_for_var_def(arm.body, name, source)
                    if sub:
                        return sub
            if isinstance(stmt, AttemptStmt):
                sub = self._search_block_for_var_def(stmt.try_body, name, source)
                if sub:
                    return sub
                if stmt.rescue_var == name:
                    rescue_line = stmt.rescue_body[0].line - 1 if stmt.rescue_body else stmt.line
                    col = self._find_identifier_col_on_line(source, rescue_line, name, stmt.column)
                    return (rescue_line, col)
                if stmt.rescue_body:
                    sub = self._search_block_for_var_def(stmt.rescue_body, name, source)
                    if sub:
                        return sub
                if stmt.ensure_body:
                    sub = self._search_block_for_var_def(stmt.ensure_body, name, source)
                    if sub:
                        return sub
            if isinstance(stmt, FnDecl):
                for p in stmt.params:
                    if p.name == name:
                        return (p.line, p.column)
                sub = self._search_block_for_var_def(stmt.body, name, source)
                if sub:
                    return sub
        return None

    @staticmethod
    def _find_identifier_col_on_line(source: str, line1: int, name: str, fallback_col1: int) -> int:
        lines = source.replace("\r\n", "\n").split("\n")
        if not (1 <= line1 <= len(lines)):
            return fallback_col1
        try:
            line_tokens = Lexer(lines[line1 - 1], filename="<line>").tokenize()
            for tok in line_tokens:
                if tok.type in (TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER) and tok.lexeme == name:
                    return tok.column
        except Exception:
            pass
        idx = lines[line1 - 1].find(name)
        return (idx + 1) if idx >= 0 else fallback_col1

    @classmethod
    def _max_line_in_nodes(cls, nodes: List[ASTNode], default_line: int) -> int:
        max_l = default_line
        for n in nodes:
            max_l = max(max_l, n.line)
            if isinstance(n, IfStmt):
                for b in n.branches:
                    max_l = max(max_l, cls._max_line_in_nodes(b.body, b.line))
                if n.else_body:
                    max_l = max(max_l, cls._max_line_in_nodes(n.else_body, max_l))
            elif isinstance(n, (ForStmt, WhileStmt, LoopStmt, FnDecl)):
                max_l = max(max_l, cls._max_line_in_nodes(n.body, n.line))
            elif isinstance(n, MatchStmt):
                for arm in n.arms:
                    max_l = max(max_l, cls._max_line_in_nodes(arm.body, arm.line))
            elif isinstance(n, AttemptStmt):
                max_l = max(max_l, cls._max_line_in_nodes(n.try_body, n.line))
                if n.rescue_body:
                    max_l = max(max_l, cls._max_line_in_nodes(n.rescue_body, max_l))
                if n.ensure_body:
                    max_l = max(max_l, cls._max_line_in_nodes(n.ensure_body, max_l))
        return max_l

    # -------------------------------------------------------------------------
    # Find References (textDocument/references)
    # -------------------------------------------------------------------------

    def on_references(self, params: dict) -> List[dict]:
        doc_id = params.get("textDocument") or {}
        pos = params.get("position") or {}
        context = params.get("context") or {}
        include_decl = bool(context.get("includeDeclaration", True))

        uri = doc_id.get("uri", "")
        line0 = int(pos.get("line", 0))
        char0 = int(pos.get("character", 0))

        doc = self._get_doc(uri)
        if doc is None:
            return []

        word, _, _ = self._word_at_position(doc.source, line0, char0)
        if not word or word in KEYWORDS:
            return []

        def_loc = self.on_definition({"textDocument": {"uri": uri}, "position": pos})
        locations: List[dict] = []

        # Scan all open/indexed workspace documents using real Lexer tokens
        target_docs = list(self.documents.values())
        if doc not in target_docs:
            target_docs.insert(0, doc)

        for d in target_docs:
            tokens = d.tokens
            if not tokens:
                try:
                    tokens = Lexer(d.source, filename=d.filename).tokenize()
                except Exception:
                    tokens = []
            for tok in tokens:
                if tok.type in (TokenType.IDENTIFIER, TokenType.TYPE_IDENTIFIER) and tok.lexeme == word:
                    loc = {
                        "uri": d.uri,
                        "range": make_lsp_range(tok.line, tok.column, len(word)),
                    }
                    if not include_decl and def_loc and loc == def_loc:
                        continue
                    locations.append(loc)

        return locations

    # -------------------------------------------------------------------------
    # Document Symbols (textDocument/documentSymbol)
    # -------------------------------------------------------------------------

    def on_document_symbol(self, params: dict) -> List[dict]:
        doc_id = params.get("textDocument") or {}
        uri = doc_id.get("uri", "")
        doc = self._get_doc(uri)
        if doc is None:
            return []

        active_ast = doc.ast if doc.ast else doc.last_valid_ast
        if active_ast is None:
            return []

        symbols_out: List[dict] = []

        if active_ast.module_decl:
            m = active_ast.module_decl
            col = self._find_identifier_col_on_line(doc.source, m.line, m.name, m.column)
            r = make_lsp_range(m.line, col, len(m.name))
            symbols_out.append(
                {
                    "name": m.name,
                    "detail": "module",
                    "kind": SYMBOL_KIND_MODULE,
                    "range": r,
                    "selectionRange": r,
                }
            )

        for stmt in active_ast.statements:
            if isinstance(stmt, TypeDecl):
                col = self._find_identifier_col_on_line(doc.source, stmt.line, stmt.name, stmt.column)
                sel_range = make_lsp_range(stmt.line, col, len(stmt.name))
                end_line = stmt.fields[-1].line if stmt.fields else stmt.line
                full_range = {
                    "start": {"line": max(0, stmt.line - 1), "character": 0},
                    "end": {"line": max(0, end_line - 1), "character": 80},
                }
                children = []
                for f in stmt.fields:
                    f_range = make_lsp_range(f.line, f.column, len(f.name))
                    children.append(
                        {
                            "name": f.name,
                            "detail": f.type_annotation,
                            "kind": SYMBOL_KIND_FIELD,
                            "range": f_range,
                            "selectionRange": f_range,
                        }
                    )
                symbols_out.append(
                    {
                        "name": stmt.name,
                        "detail": f"type ({len(stmt.fields)} fields)",
                        "kind": SYMBOL_KIND_STRUCT,
                        "range": full_range,
                        "selectionRange": sel_range,
                        "children": children,
                    }
                )
            elif isinstance(stmt, FnDecl):
                col = self._find_identifier_col_on_line(doc.source, stmt.line, stmt.name, stmt.column)
                sel_range = make_lsp_range(stmt.line, col, len(stmt.name))
                end_line = self._max_line_in_nodes(stmt.body, stmt.line)
                full_range = {
                    "start": {"line": max(0, stmt.line - 1), "character": 0},
                    "end": {"line": max(0, end_line - 1), "character": 80},
                }
                children = []
                for p in stmt.params:
                    p_range = make_lsp_range(p.line, p.column, len(p.name))
                    children.append(
                        {
                            "name": p.name,
                            "detail": f"param: {p.type_annotation}",
                            "kind": SYMBOL_KIND_VARIABLE,
                            "range": p_range,
                            "selectionRange": p_range,
                        }
                    )
                for body_stmt in stmt.body:
                    if isinstance(body_stmt, VarDecl):
                        v_col = self._find_identifier_col_on_line(doc.source, body_stmt.line, body_stmt.name, body_stmt.column)
                        v_range = make_lsp_range(body_stmt.line, v_col, len(body_stmt.name))
                        children.append(
                            {
                                "name": body_stmt.name,
                                "detail": body_stmt.type_annotation or "auto",
                                "kind": SYMBOL_KIND_VARIABLE if body_stmt.mutable else SYMBOL_KIND_CONSTANT,
                                "range": v_range,
                                "selectionRange": v_range,
                            }
                        )
                params_sig = ", ".join(f"{p.name}: {p.type_annotation}" for p in stmt.params)
                symbols_out.append(
                    {
                        "name": stmt.name,
                        "detail": f"({params_sig}) -> {stmt.return_type}",
                        "kind": SYMBOL_KIND_FUNCTION,
                        "range": full_range,
                        "selectionRange": sel_range,
                        "children": children,
                    }
                )
            elif isinstance(stmt, VarDecl):
                col = self._find_identifier_col_on_line(doc.source, stmt.line, stmt.name, stmt.column)
                r = make_lsp_range(stmt.line, col, len(stmt.name))
                symbols_out.append(
                    {
                        "name": stmt.name,
                        "detail": stmt.type_annotation or "auto",
                        "kind": SYMBOL_KIND_VARIABLE if stmt.mutable else SYMBOL_KIND_CONSTANT,
                        "range": r,
                        "selectionRange": r,
                    }
                )

        return symbols_out

    # -------------------------------------------------------------------------
    # Rename Symbols (textDocument/prepareRename & textDocument/rename)
    # -------------------------------------------------------------------------

    def on_prepare_rename(self, params: dict) -> Optional[dict]:
        doc_id = params.get("textDocument") or {}
        pos = params.get("position") or {}
        uri = doc_id.get("uri", "")
        line0 = int(pos.get("line", 0))
        char0 = int(pos.get("character", 0))

        doc = self._get_doc(uri)
        if doc is None:
            return None

        word, start_col1, length = self._word_at_position(doc.source, line0, char0)
        if not word or word in KEYWORDS or word in TYPE_KEYWORDS or word in BUILTIN_DOCS:
            raise ValueError(f"Cannot rename built-in keyword or symbol '{word}'")

        return {
            "range": make_lsp_range(line0 + 1, start_col1, length),
            "placeholder": word,
        }

    def on_rename(self, params: dict) -> dict:
        doc_id = params.get("textDocument") or {}
        pos = params.get("position") or {}
        new_name = str(params.get("newName", "")).strip()

        if not new_name or not (new_name[0].isalpha() or new_name[0] == "_") or not all(c.isalnum() or c == "_" for c in new_name):
            raise ValueError(f"Invalid identifier name '{new_name}'")
        if new_name in KEYWORDS:
            raise ValueError(f"Cannot rename symbol to reserved keyword '{new_name}'")

        prep = self.on_prepare_rename({"textDocument": doc_id, "position": pos})
        if prep is None:
            raise ValueError("No renameable symbol at cursor position")

        refs = self.on_references(
            {
                "textDocument": doc_id,
                "position": pos,
                "context": {"includeDeclaration": True},
            }
        )

        changes: Dict[str, List[dict]] = {}
        for loc in refs:
            loc_uri = loc["uri"]
            changes.setdefault(loc_uri, []).append(
                {
                    "range": loc["range"],
                    "newText": new_name,
                }
            )

        return {"changes": changes}

    # -------------------------------------------------------------------------
    # Workspace Symbol Search (workspace/symbol)
    # -------------------------------------------------------------------------

    def on_workspace_symbol(self, params: dict) -> List[dict]:
        query = str(params.get("query", "")).strip().lower()
        results: List[dict] = []

        if self.workspace_root and os.path.isdir(self.workspace_root):
            self._index_workspace_files(self.workspace_root)

        for uri, doc in self.documents.items():
            doc_symbols = self.on_document_symbol({"textDocument": {"uri": uri}})
            for sym in doc_symbols:
                if not query or query in sym["name"].lower():
                    results.append(
                        {
                            "name": sym["name"],
                            "kind": sym["kind"],
                            "location": {"uri": uri, "range": sym["selectionRange"]},
                            "containerName": doc.filename,
                        }
                    )
                for child in sym.get("children", []):
                    if not query or query in child["name"].lower():
                        results.append(
                            {
                                "name": child["name"],
                                "kind": child["kind"],
                                "location": {"uri": uri, "range": child["selectionRange"]},
                                "containerName": sym["name"],
                            }
                        )

        return results


def run_stdio_server(workspace_root: Optional[str] = None) -> int:
    """
    Runs the OBSTACLE Language Server over standard input/output using LSP
    Content-Length header framing.
    """
    server = ObstacleLanguageServer(workspace_root=workspace_root)
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer

    def send_packet(payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        header = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")
        stdout.write(header + body)
        stdout.flush()

    while True:
        content_length = 0
        while True:
            line = stdin.readline()
            if not line:
                return 0
            line_str = line.decode("ascii", errors="replace").strip()
            if not line_str:
                break
            if line_str.lower().startswith("content-length:"):
                content_length = int(line_str.split(":", 1)[1].strip())

        if content_length <= 0:
            continue

        raw_body = stdin.read(content_length)
        if not raw_body:
            return 0

        try:
            message = json.loads(raw_body.decode("utf-8"))
        except json.JSONDecodeError:
            continue

        prev_notif_len = len(server.published_notifications)
        response = server.handle_message(message)

        # Flush any newly emitted notifications (such as textDocument/publishDiagnostics)
        for notif in server.published_notifications[prev_notif_len:]:
            send_packet(notif)

        if response is not None:
            send_packet(response)

        if message.get("method") == "exit":
            return 0 if server.shutdown_requested else 1
