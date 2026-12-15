"""
OBSTACLE Generation 3 Native AOT Compiler & LLVM IR Emitter.

Provides two production code-generation backends:
  1. NativeAOTCompiler: Lowers a semantically validated OBSTACLE Program AST into
     unboxed C++20 (`int64_t`, `double`, `bool`, native stack loops, structs,
     `std::async` tasks, mutex-guarded `Channel`, `Result`/`Option`, and
     `attempt`/`rescue`/`ensure` exception handling) and compiles it via `g++ -O3`
     into a standalone native ELF machine-code executable.
  2. LLVMIRGenerator: Emits clean, inspectable SSA textual LLVM IR (`.ll`) with
     typed functions, `alloca`/`load`/`store`, integer/float ops, branches, and calls.
"""

from __future__ import annotations
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from typing import Dict, List, Optional, Tuple

from compiler.diagnostics.errors import ObstacleError
from compiler.parser.ast_nodes import (
    ASTNode,
    AssignStmt,
    AttemptStmt,
    AwaitExpr,
    BinaryExpr,
    BreakStmt,
    CallExpr,
    CastExpr,
    ContinueStmt,
    EngineDecl,
    ExprStmt,
    FnDecl,
    ForStmt,
    IdentifierExpr,
    IfStmt,
    IndexExpr,
    ListExpr,
    LiteralExpr,
    LoopStmt,
    MatchStmt,
    MemberExpr,
    OwnershipExpr,
    Program,
    RaiseStmt,
    RangeExpr,
    ReleaseStmt,
    ReturnStmt,
    SpawnExpr,
    TensorExpr,
    TryPropagateExpr,
    TypeDecl,
    UnaryExpr,
    VarDecl,
    WhileStmt,
)
from compiler.semantic.analyzer import FLOAT_TYPES, INTEGER_TYPES, normalize_type


CPP_RESERVED = {
    "alignas", "alignof", "and", "and_eq", "asm", "auto", "bitand", "bitor",
    "bool", "break", "case", "catch", "char", "char8_t", "char16_t", "char32_t",
    "class", "compl", "concept", "const", "consteval", "constexpr", "constinit",
    "const_cast", "continue", "co_await", "co_return", "co_yield", "decltype",
    "default", "delete", "do", "double", "dynamic_cast", "else", "enum",
    "explicit", "export", "extern", "false", "float", "for", "friend", "goto",
    "if", "inline", "int", "long", "mutable", "namespace", "new", "noexcept",
    "not", "not_eq", "nullptr", "operator", "or", "or_eq", "private",
    "protected", "public", "register", "reinterpret_cast", "requires", "return",
    "short", "signed", "sizeof", "static", "static_assert", "static_cast",
    "struct", "switch", "template", "this", "thread_local", "throw", "true",
    "try", "typedef", "typeid", "typename", "union", "unsigned", "using",
    "virtual", "void", "volatile", "wchar_t", "while", "xor", "xor_eq",
    "main", "std", "min", "max", "abs", "sum", "pow", "log", "sqrt", "sin",
    "cos", "floor", "ceil", "round",
}


def _safe_ident(name: str) -> str:
    if name in CPP_RESERVED:
        return f"obs_{name}"
    return name


def _cpp_string_literal(val: str) -> str:
    escaped = (
        val.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )
    return f'std::string("{escaped}")'


@dataclass
class NativeBuildResult:
    binary_path: str
    cpp_source: str
    compile_time_ms: float
    binary_size_bytes: int
    opt_level: str
    compiler_used: str

    def to_dict(self) -> dict:
        return {
            "binary_path": self.binary_path,
            "compile_time_ms": round(self.compile_time_ms, 2),
            "binary_size_bytes": self.binary_size_bytes,
            "opt_level": self.opt_level,
            "compiler": self.compiler_used,
        }


# ---------------------------------------------------------------------------
# Embedded Header-Only C++20 Runtime for Native AOT Binaries
# ---------------------------------------------------------------------------

OBSTACLE_CPP_RUNTIME = r"""
#include <algorithm>
#include <cmath>
#include <condition_variable>
#include <cstdint>
#include <fstream>
#include <functional>
#include <future>
#include <iomanip>
#include <iostream>
#include <map>
#include <memory>
#include <mutex>
#include <queue>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <type_traits>
#include <variant>
#include <vector>

namespace obs_rt {

struct ObsError : public std::runtime_error {
    std::string message;
    int64_t line = 0;
    int64_t column = 0;
    explicit ObsError(const std::string& msg, int64_t l = 0, int64_t c = 0)
        : std::runtime_error(msg), message(msg), line(l), column(c) {}
};

template <typename F>
struct ScopeGuard {
    F fn;
    explicit ScopeGuard(F f) : fn(std::move(f)) {}
    ~ScopeGuard() { fn(); }
};
template <typename F>
ScopeGuard<F> make_scope_guard(F f) { return ScopeGuard<F>(std::move(f)); }

struct ObsValue;
struct ObsMap;
struct ObsChannel;

using ObsList = std::vector<ObsValue>;

struct ObsResult {
    bool ok = true;
    std::shared_ptr<ObsValue> value;
    std::string error;
};

struct ObsOption {
    bool has_value = false;
    std::shared_ptr<ObsValue> value;
};

struct ObsValue {
    using Storage = std::variant<
        std::monostate,
        int64_t,
        double,
        bool,
        std::string,
        std::shared_ptr<ObsList>,
        std::shared_ptr<ObsMap>,
        std::shared_ptr<ObsChannel>,
        ObsResult,
        ObsOption
    >;
    Storage data;

    ObsValue() : data(std::monostate{}) {}
    ObsValue(int64_t v) : data(v) {}
    ObsValue(int v) : data(static_cast<int64_t>(v)) {}
    ObsValue(double v) : data(v) {}
    ObsValue(bool v) : data(v) {}
    ObsValue(const std::string& v) : data(v) {}
    ObsValue(const char* v) : data(std::string(v)) {}
    ObsValue(std::shared_ptr<ObsList> v) : data(std::move(v)) {}
    ObsValue(std::shared_ptr<ObsMap> v) : data(std::move(v)) {}
    ObsValue(std::shared_ptr<ObsChannel> v) : data(std::move(v)) {}
    ObsValue(const ObsResult& v) : data(v) {}
    ObsValue(const ObsOption& v) : data(v) {}

    int64_t as_int() const {
        if (auto* p = std::get_if<int64_t>(&data)) return *p;
        if (auto* p = std::get_if<double>(&data)) return static_cast<int64_t>(*p);
        if (auto* p = std::get_if<bool>(&data)) return *p ? 1 : 0;
        if (auto* p = std::get_if<std::string>(&data)) return std::stoll(*p);
        return 0;
    }

    double as_float() const {
        if (auto* p = std::get_if<double>(&data)) return *p;
        if (auto* p = std::get_if<int64_t>(&data)) return static_cast<double>(*p);
        if (auto* p = std::get_if<bool>(&data)) return *p ? 1.0 : 0.0;
        if (auto* p = std::get_if<std::string>(&data)) return std::stod(*p);
        return 0.0;
    }

    bool as_bool() const {
        if (auto* p = std::get_if<bool>(&data)) return *p;
        if (auto* p = std::get_if<int64_t>(&data)) return *p != 0;
        if (auto* p = std::get_if<double>(&data)) return *p != 0.0;
        if (auto* p = std::get_if<std::string>(&data)) return !p->empty();
        return !std::holds_alternative<std::monostate>(data);
    }

    std::string as_string() const;
};

struct ObsMap {
    std::map<std::string, ObsValue> entries;
};

struct ObsChannel {
    std::mutex mtx;
    std::condition_variable cv;
    std::queue<ObsValue> q;

    bool send(const ObsValue& v) {
        {
            std::lock_guard<std::mutex> lock(mtx);
            q.push(v);
        }
        cv.notify_one();
        return true;
    }

    ObsValue recv() {
        std::unique_lock<std::mutex> lock(mtx);
        cv.wait(lock, [this]() { return !q.empty(); });
        ObsValue v = std::move(q.front());
        q.pop();
        return v;
    }

    int64_t len() {
        std::lock_guard<std::mutex> lock(mtx);
        return static_cast<int64_t>(q.size());
    }
};

template <typename T>
struct ObsTask {
    std::shared_future<T> fut;
    explicit ObsTask(std::future<T>&& f) : fut(f.share()) {}
    T await_value() { return fut.get(); }
    bool done() const {
        return fut.wait_for(std::chrono::seconds(0)) == std::future_status::ready;
    }
};

inline std::mutex& stdout_mutex() {
    static std::mutex m;
    return m;
}

inline std::string fmt_double(double v) {
    std::ostringstream oss;
    oss << std::setprecision(15) << v;
    std::string s = oss.str();
    if (s.find('.') == std::string::npos && s.find('e') == std::string::npos && s.find('E') == std::string::npos) {
        s += ".0";
    }
    return s;
}

inline std::string to_str(int64_t v) { return std::to_string(v); }
inline std::string to_str(double v) { return fmt_double(v); }
inline std::string to_str(bool v) { return v ? "true" : "false"; }
inline std::string to_str(const std::string& v) { return v; }
inline std::string to_str(const char* v) { return std::string(v); }
inline std::string to_str(const ObsValue& v) { return v.as_string(); }
inline std::string to_str(const ObsResult& r) {
    if (r.ok) return "Ok(" + (r.value ? r.value->as_string() : "Void") + ")";
    return "Err(" + r.error + ")";
}
inline std::string to_str(const ObsOption& o) {
    if (o.has_value) return "Some(" + (o.value ? o.value->as_string() : "Void") + ")";
    return "None";
}
template <typename T>
inline std::string to_str(const std::vector<T>& vec) {
    std::string out = "[";
    for (size_t i = 0; i < vec.size(); ++i) {
        if (i > 0) out += ", ";
        out += to_str(vec[i]);
    }
    out += "]";
    return out;
}
template <typename T>
inline std::string to_str(const std::shared_ptr<std::vector<T>>& vec) {
    if (!vec) return "[]";
    return to_str(*vec);
}
inline std::string to_str(const std::shared_ptr<ObsMap>& m) {
    if (!m) return "{}";
    std::string out = "{";
    bool first = true;
    for (const auto& [k, v] : m->entries) {
        if (!first) out += ", ";
        first = false;
        out += k + ": " + v.as_string();
    }
    out += "}";
    return out;
}
inline std::string to_str(const std::shared_ptr<ObsChannel>& ch) {
    return "Channel(len=" + std::to_string(ch ? ch->len() : 0) + ")";
}

inline std::string ObsValue::as_string() const {
    return std::visit([](const auto& arg) -> std::string {
        using T = std::decay_t<decltype(arg)>;
        if constexpr (std::is_same_v<T, std::monostate>) return "Void";
        else if constexpr (std::is_same_v<T, int64_t>) return std::to_string(arg);
        else if constexpr (std::is_same_v<T, double>) return fmt_double(arg);
        else if constexpr (std::is_same_v<T, bool>) return arg ? "true" : "false";
        else if constexpr (std::is_same_v<T, std::string>) return arg;
        else if constexpr (std::is_same_v<T, std::shared_ptr<ObsList>>) return to_str(arg);
        else if constexpr (std::is_same_v<T, std::shared_ptr<ObsMap>>) return to_str(arg);
        else if constexpr (std::is_same_v<T, std::shared_ptr<ObsChannel>>) return to_str(arg);
        else if constexpr (std::is_same_v<T, ObsResult>) return to_str(arg);
        else if constexpr (std::is_same_v<T, ObsOption>) return to_str(arg);
        else return "";
    }, data);
}

inline ObsValue operator+(const ObsValue& a, const ObsValue& b) {
    if (std::holds_alternative<std::string>(a.data) || std::holds_alternative<std::string>(b.data))
        return ObsValue(a.as_string() + b.as_string());
    if (std::holds_alternative<double>(a.data) || std::holds_alternative<double>(b.data))
        return ObsValue(a.as_float() + b.as_float());
    return ObsValue(a.as_int() + b.as_int());
}
inline ObsValue operator-(const ObsValue& a, const ObsValue& b) {
    if (std::holds_alternative<double>(a.data) || std::holds_alternative<double>(b.data))
        return ObsValue(a.as_float() - b.as_float());
    return ObsValue(a.as_int() - b.as_int());
}
inline ObsValue operator*(const ObsValue& a, const ObsValue& b) {
    if (std::holds_alternative<double>(a.data) || std::holds_alternative<double>(b.data))
        return ObsValue(a.as_float() * b.as_float());
    return ObsValue(a.as_int() * b.as_int());
}
inline ObsValue operator/(const ObsValue& a, const ObsValue& b) {
    if (b.as_float() == 0.0) throw ObsError("Division by zero");
    if (std::holds_alternative<int64_t>(a.data) && std::holds_alternative<int64_t>(b.data)) {
        int64_t ia = a.as_int(), ib = b.as_int();
        if (ia % ib == 0) return ObsValue(ia / ib);
        return ObsValue(static_cast<double>(ia) / static_cast<double>(ib));
    }
    return ObsValue(a.as_float() / b.as_float());
}
inline bool operator==(const ObsValue& a, const ObsValue& b) {
    if (std::holds_alternative<std::string>(a.data) && std::holds_alternative<std::string>(b.data))
        return std::get<std::string>(a.data) == std::get<std::string>(b.data);
    if (std::holds_alternative<bool>(a.data) && std::holds_alternative<bool>(b.data))
        return std::get<bool>(a.data) == std::get<bool>(b.data);
    if ((std::holds_alternative<int64_t>(a.data) || std::holds_alternative<double>(a.data)) &&
        (std::holds_alternative<int64_t>(b.data) || std::holds_alternative<double>(b.data)))
        return a.as_float() == b.as_float();
    return a.as_string() == b.as_string();
}
inline bool operator!=(const ObsValue& a, const ObsValue& b) { return !(a == b); }

template <typename... Args>
inline void obs_show(const Args&... args) {
    std::lock_guard<std::mutex> lock(stdout_mutex());
    bool first = true;
    auto emit_one = [&](const auto& x) {
        if (!first) std::cout << " ";
        first = false;
        std::cout << to_str(x);
    };
    (emit_one(args), ...);
    std::cout << "\n";
}

inline int64_t safe_div_int(int64_t a, int64_t b) {
    if (b == 0) throw ObsError("Division by zero");
    return a / b;
}
inline double safe_div_float(double a, double b) {
    if (b == 0.0) throw ObsError("Division by zero");
    return a / b;
}
inline int64_t safe_mod_int(int64_t a, int64_t b) {
    if (b == 0) throw ObsError("Modulo by zero");
    return a % b;
}

inline std::vector<int64_t> make_range(int64_t start, int64_t end, bool inclusive) {
    std::vector<int64_t> out;
    int64_t stop = inclusive ? end + 1 : end;
    if (stop > start) {
        out.reserve(static_cast<size_t>(stop - start));
        for (int64_t i = start; i < stop; ++i) out.push_back(i);
    }
    return out;
}

inline int64_t obs_len(const std::string& s) { return static_cast<int64_t>(s.size()); }
template <typename T>
inline int64_t obs_len(const std::vector<T>& v) { return static_cast<int64_t>(v.size()); }
template <typename T>
inline int64_t obs_len(const std::shared_ptr<std::vector<T>>& v) { return v ? static_cast<int64_t>(v->size()) : 0; }
inline int64_t obs_len(const std::shared_ptr<ObsMap>& m) { return m ? static_cast<int64_t>(m->entries.size()) : 0; }

inline ObsResult make_ok(const ObsValue& v) {
    return ObsResult{true, std::make_shared<ObsValue>(v), ""};
}
inline ObsResult make_err(const std::string& e) {
    return ObsResult{false, nullptr, e};
}
inline ObsOption make_some(const ObsValue& v) {
    return ObsOption{true, std::make_shared<ObsValue>(v)};
}
inline ObsOption make_none() {
    return ObsOption{false, nullptr};
}
inline ObsValue obs_unwrap(const ObsResult& r) {
    if (!r.ok) throw ObsError("Called unwrap() on Err: " + r.error);
    return r.value ? *r.value : ObsValue();
}
inline ObsValue obs_unwrap(const ObsOption& o) {
    if (!o.has_value) throw ObsError("Called unwrap() on None");
    return o.value ? *o.value : ObsValue();
}
inline ObsValue obs_unwrap_or(const ObsResult& r, const ObsValue& def) {
    return (r.ok && r.value) ? *r.value : def;
}
inline ObsValue obs_unwrap_or(const ObsOption& o, const ObsValue& def) {
    return (o.has_value && o.value) ? *o.value : def;
}

inline std::string text_upper(std::string s) {
    std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c){ return static_cast<char>(std::toupper(c)); });
    return s;
}
inline std::string text_lower(std::string s) {
    std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c){ return static_cast<char>(std::tolower(c)); });
    return s;
}
inline std::string text_trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    size_t b = s.find_last_not_of(" \t\r\n");
    return s.substr(a, b - a + 1);
}
inline bool text_contains(const std::string& s, const std::string& sub) {
    return s.find(sub) != std::string::npos;
}
inline std::string text_replace(std::string s, const std::string& from, const std::string& to) {
    if (from.empty()) return s;
    size_t pos = 0;
    while ((pos = s.find(from, pos)) != std::string::npos) {
        s.replace(pos, from.size(), to);
        pos += to.size();
    }
    return s;
}

inline std::shared_ptr<ObsMap> map_new() { return std::make_shared<ObsMap>(); }
inline std::shared_ptr<ObsMap> map_set(const std::shared_ptr<ObsMap>& m, const std::string& k, const ObsValue& v) {
    m->entries[k] = v;
    return m;
}
inline ObsValue map_get(const std::shared_ptr<ObsMap>& m, const std::string& k) {
    auto it = m->entries.find(k);
    if (it == m->entries.end()) throw ObsError("Key '" + k + "' not found in Map");
    return it->second;
}
inline bool map_has(const std::shared_ptr<ObsMap>& m, const std::string& k) {
    return m && m->entries.find(k) != m->entries.end();
}
inline int64_t map_len(const std::shared_ptr<ObsMap>& m) {
    return m ? static_cast<int64_t>(m->entries.size()) : 0;
}

inline std::shared_ptr<ObsChannel> channel_new() { return std::make_shared<ObsChannel>(); }
inline bool channel_send(const std::shared_ptr<ObsChannel>& ch, const ObsValue& v) { return ch->send(v); }
inline ObsValue channel_recv(const std::shared_ptr<ObsChannel>& ch) { return ch->recv(); }
inline int64_t channel_len(const std::shared_ptr<ObsChannel>& ch) { return ch->len(); }

inline void sleep_ms(int64_t ms) {
    if (ms > 0) std::this_thread::sleep_for(std::chrono::milliseconds(ms));
}

inline std::string io_read_text(const std::string& path) {
    std::ifstream ifs(path);
    if (!ifs) throw ObsError("File not found: " + path);
    std::ostringstream oss;
    oss << ifs.rdbuf();
    return oss.str();
}
inline bool io_write_text(const std::string& path, const std::string& content) {
    std::ofstream ofs(path);
    if (!ofs) return false;
    ofs << content;
    return true;
}
inline bool io_file_exists(const std::string& path) {
    std::ifstream ifs(path);
    return ifs.good();
}

template <typename A, typename B>
inline bool assert_eq(const A& a, const B& b) {
    if (to_str(a) != to_str(b)) {
        throw ObsError("Assertion failed: expected " + to_str(b) + ", got " + to_str(a));
    }
    return true;
}
inline bool assert_true(bool cond, const std::string& msg = "Assertion failed: condition was false") {
    if (!cond) throw ObsError(msg);
    return true;
}

} // namespace obs_rt
"""


class NativeAOTCompiler:
    """
    Compiles a validated OBSTACLE Program AST to unboxed C++20 and links a
    standalone native ELF binary via `g++ -std=c++20 -O3 -pthread`.
    """

    def __init__(self) -> None:
        self.types: Dict[str, TypeDecl] = {}
        self.functions: Dict[str, FnDecl] = {}
        self.fn_return_types: Dict[str, str] = {}
        self.fn_param_types: Dict[str, List[str]] = {}
        self.type_scopes: List[Dict[str, str]] = [{}]
        self.current_fn_ret: str = "Void"
        self._tmp_counter: int = 0

    def _new_tmp(self, prefix: str = "tmp") -> str:
        self._tmp_counter += 1
        return f"__obs_{prefix}_{self._tmp_counter}"

    def _push_scope(self) -> None:
        self.type_scopes.append({})

    def _pop_scope(self) -> None:
        if len(self.type_scopes) > 1:
            self.type_scopes.pop()

    def _define_var_type(self, name: str, t: str) -> None:
        self.type_scopes[-1][name] = t

    def _lookup_var_type(self, name: str) -> str:
        for sc in reversed(self.type_scopes):
            if name in sc:
                return sc[name]
        return "Any"

    def _obs_to_cpp_type(self, obs_type: str) -> str:
        t = normalize_type(obs_type)
        if t in INTEGER_TYPES:
            return "int64_t"
        if t in FLOAT_TYPES:
            return "double"
        if t == "Bool":
            return "bool"
        if t == "String":
            return "std::string"
        if t == "Void":
            return "void"
        if t == "Map" or t.startswith("Map["):
            return "std::shared_ptr<obs_rt::ObsMap>"
        if t == "Channel" or t.startswith("Channel["):
            return "std::shared_ptr<obs_rt::ObsChannel>"
        if t == "Result" or t.startswith("Result["):
            return "obs_rt::ObsResult"
        if t == "Option" or t.startswith("Option["):
            return "obs_rt::ObsOption"
        if t.startswith("Task[") and t.endswith("]"):
            inner_cpp = self._obs_to_cpp_type(t[5:-1])
            if inner_cpp == "void":
                inner_cpp = "int64_t"
            return f"std::shared_ptr<obs_rt::ObsTask<{inner_cpp}>>"
        if t == "Task":
            return "std::shared_ptr<obs_rt::ObsTask<obs_rt::ObsValue>>"
        if t.startswith("List[") and t.endswith("]"):
            inner_t = normalize_type(t[5:-1])
            inner_cpp = self._obs_to_cpp_type(inner_t)
            if inner_cpp == "void":
                inner_cpp = "obs_rt::ObsValue"
            return f"std::vector<{inner_cpp}>"
        if t in self.types:
            return _safe_ident(t)
        return "obs_rt::ObsValue"

    def _infer_fn_return_type(self, fn: FnDecl) -> str:
        if fn.return_type_explicit:
            return normalize_type(fn.return_type)
        # Scan body for return statements to infer concrete unboxed return type when possible
        inferred: Optional[str] = None
        self._push_scope()
        for p in fn.params:
            pt = normalize_type(p.type_annotation)
            if pt == "Any" and p.default_value is not None:
                pt = self._infer_expr_type(p.default_value)
            self._define_var_type(p.name, pt)
        for s in fn.body:
            inferred = self._scan_return_type(s, inferred)
        self._pop_scope()
        return inferred or "Void"

    def _scan_return_type(self, node: ASTNode, cur: Optional[str]) -> Optional[str]:
        if isinstance(node, VarDecl):
            vt = normalize_type(node.type_annotation) if node.type_annotation else self._infer_expr_type(node.initializer)
            self._define_var_type(node.name, vt)
            return cur
        if isinstance(node, ReturnStmt):
            rt = "Void" if node.value is None else self._infer_expr_type(node.value)
            if cur is None:
                return rt
            if cur == rt:
                return cur
            if cur in INTEGER_TYPES and rt in FLOAT_TYPES:
                return "Float64"
            if cur in FLOAT_TYPES and rt in INTEGER_TYPES:
                return "Float64"
            return "Any"
        if isinstance(node, IfStmt):
            for br in node.branches:
                for s in br.body:
                    cur = self._scan_return_type(s, cur)
            if node.else_body:
                for s in node.else_body:
                    cur = self._scan_return_type(s, cur)
        elif isinstance(node, (ForStmt, WhileStmt, LoopStmt)):
            for s in node.body:
                cur = self._scan_return_type(s, cur)
        elif isinstance(node, MatchStmt):
            for arm in node.arms:
                for s in arm.body:
                    cur = self._scan_return_type(s, cur)
        return cur

    def _infer_expr_type(self, expr: ASTNode) -> str:
        if isinstance(expr, LiteralExpr):
            return normalize_type(expr.literal_type)
        if isinstance(expr, IdentifierExpr):
            if expr.name == "None":
                return "Option"
            return self._lookup_var_type(expr.name)
        if isinstance(expr, OwnershipExpr):
            return self._infer_expr_type(expr.operand)
        if isinstance(expr, CastExpr):
            return normalize_type(expr.target_type)
        if isinstance(expr, RangeExpr):
            return "List[Int]"
        if isinstance(expr, ListExpr):
            if not expr.elements:
                return "List[Any]"
            et = self._infer_expr_type(expr.elements[0])
            return f"List[{et}]"
        if isinstance(expr, UnaryExpr):
            if expr.operator == "not":
                return "Bool"
            return self._infer_expr_type(expr.operand)
        if isinstance(expr, BinaryExpr):
            if expr.operator in ("and", "or", "==", "!=", "<", "<=", ">", ">="):
                return "Bool"
            lt = self._infer_expr_type(expr.left)
            rt = self._infer_expr_type(expr.right)
            if expr.operator == "+" and (lt == "String" or rt == "String"):
                return "String"
            if lt in INTEGER_TYPES and rt in INTEGER_TYPES:
                return "Int"
            if (lt in INTEGER_TYPES or lt in FLOAT_TYPES) and (rt in INTEGER_TYPES or rt in FLOAT_TYPES):
                return "Float64"
            return "Any"
        if isinstance(expr, SpawnExpr):
            inner = self._infer_expr_type(expr.expr)
            return f"Task[{inner}]" if inner != "Any" else "Task"
        if isinstance(expr, AwaitExpr):
            inner = self._infer_expr_type(expr.expr)
            if inner.startswith("Task[") and inner.endswith("]"):
                return normalize_type(inner[5:-1])
            return "Any"
        if isinstance(expr, TryPropagateExpr):
            return "Any"
        if isinstance(expr, CallExpr) and isinstance(expr.callee, IdentifierExpr):
            cname = expr.callee.name
            if cname in self.fn_return_types:
                return self.fn_return_types[cname]
            if cname in self.types:
                return cname
            builtin_rets = {
                "str": "String", "int": "Int", "float": "Float64", "bool": "Bool",
                "len": "Int", "abs": "Float64", "sqrt": "Float64", "sin": "Float64",
                "cos": "Float64", "floor": "Int", "ceil": "Int", "round": "Int",
                "pow": "Float64", "log": "Float64", "pi": "Float64",
                "text_upper": "String", "text_lower": "String", "text_trim": "String",
                "text_replace": "String", "text_contains": "Bool",
                "map_new": "Map", "map_set": "Map", "map_has": "Bool", "map_len": "Int",
                "channel_new": "Channel", "channel_send": "Bool", "channel_len": "Int",
                "Ok": "Result", "Err": "Result", "Some": "Option",
                "is_ok": "Bool", "is_err": "Bool", "is_some": "Bool", "is_none": "Bool",
                "io_read_text": "String", "io_write_text": "Bool", "io_file_exists": "Bool",
                "range": "List[Int]",
            }
            if cname in builtin_rets:
                return builtin_rets[cname]
            return "Any"
        if isinstance(expr, MemberExpr):
            ot = self._infer_expr_type(expr.object_expr)
            if ot in self.types:
                for f in self.types[ot].fields:
                    if f.name == expr.property_name:
                        return normalize_type(f.type_annotation)
            if ot == "Error" and expr.property_name == "message":
                return "String"
            if ot == "Channel" and expr.property_name == "len":
                return "Int"
            if ot.startswith("Task") and expr.property_name == "done":
                return "Bool"
            return "Any"
        if isinstance(expr, IndexExpr):
            ot = self._infer_expr_type(expr.object_expr)
            if ot.startswith("List[") and ot.endswith("]"):
                return normalize_type(ot[5:-1])
            if ot == "String":
                return "String"
            return "Any"
        return "Any"

    def generate_cpp(self, program: Program) -> str:
        # Collect structs & functions first
        top_stmts: List[ASTNode] = []
        for stmt in program.statements:
            if isinstance(stmt, TypeDecl):
                self.types[stmt.name] = stmt
            elif isinstance(stmt, FnDecl):
                self.functions[stmt.name] = stmt
            else:
                top_stmts.append(stmt)

        # Precompute parameter and return types for all user functions
        for fn in self.functions.values():
            ptypes = []
            for p in fn.params:
                pt = normalize_type(p.type_annotation)
                if pt == "Any" and p.default_value is not None:
                    pt = self._infer_expr_type(p.default_value)
                ptypes.append(pt)
            self.fn_param_types[fn.name] = ptypes
            self.fn_return_types[fn.name] = (
                normalize_type(fn.return_type) if fn.return_type_explicit else "Any"
            )

        # Second pass to refine inferred return types for `action` without `->`
        for fn in self.functions.values():
            if not fn.return_type_explicit:
                self.fn_return_types[fn.name] = self._infer_fn_return_type(fn)

        lines: List[str] = []
        lines.append("// Generated by OBSTACLE Native AOT Compiler (Generation 3)")
        lines.append(OBSTACLE_CPP_RUNTIME)
        lines.append("")

        # 1. Emit user structs
        for td in self.types.values():
            sname = _safe_ident(td.name)
            lines.append(f"struct {sname} {{")
            for f in td.fields:
                ft = self._obs_to_cpp_type(f.type_annotation)
                lines.append(f"    {ft} {_safe_ident(f.name)}{{}};")
            lines.append("};")
            # Emit to_str overload for struct
            lines.append(f"namespace obs_rt {{ inline std::string to_str(const {sname}& s) {{")
            parts = []
            for idx, f in enumerate(td.fields):
                sep = '", "' if idx > 0 else '""'
                parts.append(f'std::string({sep}) + "{f.name}: " + to_str(s.{_safe_ident(f.name)})')
            body_expr = " + ".join(parts) if parts else '""'
            lines.append(f'    return std::string("{td.name}(") + {body_expr} + ")";')
            lines.append("} }")
            lines.append("")

        # 2. Emit forward declarations for all user functions
        for fn in self.functions.values():
            lines.append(self._emit_fn_signature(fn) + ";")
        if self.functions:
            lines.append("")

        # 3. Emit user function definitions
        for fn in self.functions.values():
            lines.extend(self._emit_fn_def(fn))
            lines.append("")

        # 4. Emit C++ main() executing top-level statements
        lines.append("int main() {")
        lines.append("    try {")
        self.current_fn_ret = "Void"
        self._push_scope()
        for stmt in top_stmts:
            self._emit_stmt(stmt, lines, indent=2)
        self._pop_scope()
        lines.append("    } catch (const obs_rt::ObsError& err) {")
        lines.append('        std::cerr << "[RuntimeError] " << err.message << "\\n";')
        lines.append("        return 1;")
        lines.append("    } catch (const std::exception& ex) {")
        lines.append('        std::cerr << "[RuntimeError] " << ex.what() << "\\n";')
        lines.append("        return 1;")
        lines.append("    }")
        lines.append("    return 0;")
        lines.append("}")
        return "\n".join(lines) + "\n"

    def _emit_fn_signature(self, fn: FnDecl) -> str:
        ret_t = self._obs_to_cpp_type(self.fn_return_types[fn.name])
        fname = _safe_ident(fn.name)
        params_s = []
        for p, pt in zip(fn.params, self.fn_param_types[fn.name]):
            cpp_pt = self._obs_to_cpp_type(pt)
            params_s.append(f"{cpp_pt} {_safe_ident(p.name)}")
        return f"{ret_t} {fname}({', '.join(params_s)})"

    def _emit_fn_def(self, fn: FnDecl) -> List[str]:
        out: List[str] = [self._emit_fn_signature(fn) + " {"]
        prev_ret = self.current_fn_ret
        self.current_fn_ret = self.fn_return_types[fn.name]
        self._push_scope()
        for p, pt in zip(fn.params, self.fn_param_types[fn.name]):
            self._define_var_type(p.name, pt)
        for s in fn.body:
            self._emit_stmt(s, out, indent=1)
        self._pop_scope()
        self.current_fn_ret = prev_ret
        out.append("}")
        return out

    def _emit_stmt(self, node: ASTNode, out: List[str], indent: int) -> None:
        pad = "    " * indent

        if isinstance(node, VarDecl):
            if node.is_reassignment:
                val_cpp = self._emit_expr(node.initializer)
                target_t = self._lookup_var_type(node.name)
                val_cpp = self._coerce_cpp(val_cpp, self._infer_expr_type(node.initializer), target_t)
                out.append(f"{pad}{_safe_ident(node.name)} = {val_cpp};")
                return

            inferred_t = self._infer_expr_type(node.initializer)
            final_t = normalize_type(node.type_annotation) if node.type_annotation else inferred_t
            self._define_var_type(node.name, final_t)
            cpp_t = self._obs_to_cpp_type(final_t)
            val_cpp = self._coerce_cpp(self._emit_expr(node.initializer), inferred_t, final_t)
            out.append(f"{pad}{cpp_t} {_safe_ident(node.name)} = {val_cpp};")
            return

        if isinstance(node, AssignStmt):
            tgt_cpp = self._emit_expr(node.target)
            val_cpp = self._emit_expr(node.value)
            tgt_t = self._infer_expr_type(node.target)
            val_t = self._infer_expr_type(node.value)
            val_cpp = self._coerce_cpp(val_cpp, val_t, tgt_t)
            out.append(f"{pad}{tgt_cpp} {node.operator} {val_cpp};")
            return

        if isinstance(node, IfStmt):
            for idx, br in enumerate(node.branches):
                kw = "if" if idx == 0 else "else if"
                cond_cpp = self._emit_bool_expr(br.condition)
                out.append(f"{pad}{kw} ({cond_cpp}) {{")
                self._push_scope()
                for s in br.body:
                    self._emit_stmt(s, out, indent + 1)
                self._pop_scope()
                out.append(f"{pad}}}")
            if node.else_body is not None:
                out.append(f"{pad}else {{")
                self._push_scope()
                for s in node.else_body:
                    self._emit_stmt(s, out, indent + 1)
                self._pop_scope()
                out.append(f"{pad}}}")
            return

        if isinstance(node, ForStmt):
            iter_var = _safe_ident(node.iterator_name)
            # Fast-path unboxed C++ loop for `a..b`, `a..=b`, and `range(...)`!
            if isinstance(node.iterable, RangeExpr):
                start_cpp = self._coerce_cpp(self._emit_expr(node.iterable.start), self._infer_expr_type(node.iterable.start), "Int")
                end_cpp = self._coerce_cpp(self._emit_expr(node.iterable.end), self._infer_expr_type(node.iterable.end), "Int")
                cmp_op = "<=" if node.iterable.inclusive else "<"
                end_tmp = self._new_tmp("end")
                out.append(f"{pad}for (int64_t {iter_var} = {start_cpp}, {end_tmp} = {end_cpp}; {iter_var} {cmp_op} {end_tmp}; ++{iter_var}) {{")
                self._push_scope()
                self._define_var_type(node.iterator_name, "Int")
                for s in node.body:
                    self._emit_stmt(s, out, indent + 1)
                self._pop_scope()
                out.append(f"{pad}}}")
                return

            if (
                isinstance(node.iterable, CallExpr)
                and isinstance(node.iterable.callee, IdentifierExpr)
                and node.iterable.callee.name == "range"
                and 1 <= len(node.iterable.args) <= 3
            ):
                args = node.iterable.args
                if len(args) == 1:
                    start_c = "0"
                    end_c = self._coerce_cpp(self._emit_expr(args[0].value), self._infer_expr_type(args[0].value), "Int")
                    step_c = "1"
                elif len(args) == 2:
                    start_c = self._coerce_cpp(self._emit_expr(args[0].value), self._infer_expr_type(args[0].value), "Int")
                    end_c = self._coerce_cpp(self._emit_expr(args[1].value), self._infer_expr_type(args[1].value), "Int")
                    step_c = "1"
                else:
                    start_c = self._coerce_cpp(self._emit_expr(args[0].value), self._infer_expr_type(args[0].value), "Int")
                    end_c = self._coerce_cpp(self._emit_expr(args[1].value), self._infer_expr_type(args[1].value), "Int")
                    step_c = self._coerce_cpp(self._emit_expr(args[2].value), self._infer_expr_type(args[2].value), "Int")
                end_tmp = self._new_tmp("rend")
                out.append(f"{pad}for (int64_t {iter_var} = {start_c}, {end_tmp} = {end_c}; {iter_var} < {end_tmp}; {iter_var} += {step_c}) {{")
                self._push_scope()
                self._define_var_type(node.iterator_name, "Int")
                for s in node.body:
                    self._emit_stmt(s, out, indent + 1)
                self._pop_scope()
                out.append(f"{pad}}}")
                return

            iter_t = self._infer_expr_type(node.iterable)
            elem_t = iter_t[5:-1] if (iter_t.startswith("List[") and iter_t.endswith("]")) else "Any"
            iter_cpp = self._emit_expr(node.iterable)
            out.append(f"{pad}for (const auto& {iter_var} : {iter_cpp}) {{")
            self._push_scope()
            self._define_var_type(node.iterator_name, normalize_type(elem_t))
            for s in node.body:
                self._emit_stmt(s, out, indent + 1)
            self._pop_scope()
            out.append(f"{pad}}}")
            return

        if isinstance(node, WhileStmt):
            cond_cpp = self._emit_bool_expr(node.condition)
            out.append(f"{pad}while ({cond_cpp}) {{")
            self._push_scope()
            for s in node.body:
                self._emit_stmt(s, out, indent + 1)
            self._pop_scope()
            out.append(f"{pad}}}")
            return

        if isinstance(node, LoopStmt):
            if node.count_expr is not None:
                cnt_cpp = self._coerce_cpp(self._emit_expr(node.count_expr), self._infer_expr_type(node.count_expr), "Int")
                iv = self._new_tmp("li")
                lim = self._new_tmp("llim")
                out.append(f"{pad}for (int64_t {iv} = 0, {lim} = {cnt_cpp}; {iv} < {lim}; ++{iv}) {{")
            else:
                out.append(f"{pad}while (true) {{")
            self._push_scope()
            for s in node.body:
                self._emit_stmt(s, out, indent + 1)
            self._pop_scope()
            out.append(f"{pad}}}")
            return

        if isinstance(node, BreakStmt):
            out.append(f"{pad}break;")
            return

        if isinstance(node, ContinueStmt):
            out.append(f"{pad}continue;")
            return

        if isinstance(node, MatchStmt):
            subj_tmp = self._new_tmp("match")
            subj_cpp = self._emit_expr(node.subject)
            out.append(f"{pad}auto {subj_tmp} = {subj_cpp};")
            for idx, arm in enumerate(node.arms):
                if arm.pattern is None:
                    kw = "else" if idx > 0 else "if (true)"
                    out.append(f"{pad}{kw} {{")
                else:
                    pat_cpp = self._emit_expr(arm.pattern)
                    kw = "if" if idx == 0 else "else if"
                    out.append(f"{pad}{kw} ({subj_tmp} == {pat_cpp}) {{")
                self._push_scope()
                for s in arm.body:
                    self._emit_stmt(s, out, indent + 1)
                self._pop_scope()
                out.append(f"{pad}}}")
            return

        if isinstance(node, AttemptStmt):
            out.append(f"{pad}{{")
            if node.ensure_body is not None:
                guard_name = self._new_tmp("ensure")
                out.append(f"{pad}    auto {guard_name} = obs_rt::make_scope_guard([&]() {{")
                self._push_scope()
                for s in node.ensure_body:
                    self._emit_stmt(s, out, indent + 2)
                self._pop_scope()
                out.append(f"{pad}    }});")
            if node.rescue_body is not None:
                out.append(f"{pad}    try {{")
                self._push_scope()
                for s in node.try_body:
                    self._emit_stmt(s, out, indent + 2)
                self._pop_scope()
                rvar = _safe_ident(node.rescue_var) if node.rescue_var else self._new_tmp("err")
                out.append(f"{pad}    }} catch (const obs_rt::ObsError& {rvar}) {{")
                self._push_scope()
                if node.rescue_var:
                    self._define_var_type(node.rescue_var, "Error")
                for s in node.rescue_body:
                    self._emit_stmt(s, out, indent + 2)
                self._pop_scope()
                out.append(f"{pad}    }}")
            else:
                self._push_scope()
                for s in node.try_body:
                    self._emit_stmt(s, out, indent + 1)
                self._pop_scope()
            out.append(f"{pad}}}")
            return

        if isinstance(node, RaiseStmt):
            msg_cpp = self._emit_expr(node.message_expr)
            out.append(f"{pad}throw obs_rt::ObsError(obs_rt::to_str({msg_cpp}), {node.line}, {node.column});")
            return

        if isinstance(node, ReturnStmt):
            if node.value is None:
                out.append(f"{pad}return;")
            else:
                val_cpp = self._emit_expr(node.value)
                val_t = self._infer_expr_type(node.value)
                val_cpp = self._coerce_cpp(val_cpp, val_t, self.current_fn_ret)
                out.append(f"{pad}return {val_cpp};")
            return

        if isinstance(node, ReleaseStmt):
            out.append(f"{pad}(void)({self._emit_expr(node.target)});")
            return

        if isinstance(node, ExprStmt):
            out.append(f"{pad}{self._emit_expr(node.expression)};")
            return

        if isinstance(node, EngineDecl):
            out.append(f"{pad}// engine decl '{node.name}' skipped in native compute backend")
            return

    def _emit_bool_expr(self, expr: ASTNode) -> str:
        e_cpp = self._emit_expr(expr)
        et = self._infer_expr_type(expr)
        if et == "Bool":
            return e_cpp
        if et == "Any":
            return f"({e_cpp}).as_bool()"
        return f"static_cast<bool>({e_cpp})"

    def _coerce_cpp(self, expr_cpp: str, actual_t: str, expected_t: str) -> str:
        exp = normalize_type(expected_t)
        act = normalize_type(actual_t)
        if exp == act or exp == "Void":
            return expr_cpp
        if exp == "Any":
            return f"obs_rt::ObsValue({expr_cpp})"
        if act == "Any":
            if exp in INTEGER_TYPES:
                return f"({expr_cpp}).as_int()"
            if exp in FLOAT_TYPES:
                return f"({expr_cpp}).as_float()"
            if exp == "Bool":
                return f"({expr_cpp}).as_bool()"
            if exp == "String":
                return f"({expr_cpp}).as_string()"
            return expr_cpp
        if exp in FLOAT_TYPES and act in INTEGER_TYPES:
            return f"static_cast<double>({expr_cpp})"
        if exp in INTEGER_TYPES and act in FLOAT_TYPES:
            return f"static_cast<int64_t>({expr_cpp})"
        return expr_cpp

    def _emit_expr(self, expr: ASTNode) -> str:
        if isinstance(expr, LiteralExpr):
            if expr.literal_type == "Int":
                return f"int64_t({expr.value}LL)"
            if expr.literal_type == "Float64":
                return f"double({repr(float(expr.value))})"
            if expr.literal_type == "Bool":
                return "true" if expr.value else "false"
            if expr.literal_type == "String":
                return _cpp_string_literal(str(expr.value))
            return "obs_rt::ObsValue()"

        if isinstance(expr, IdentifierExpr):
            if expr.name == "None":
                return "obs_rt::make_none()"
            return _safe_ident(expr.name)

        if isinstance(expr, OwnershipExpr):
            return self._emit_expr(expr.operand)

        if isinstance(expr, RangeExpr):
            s = self._coerce_cpp(self._emit_expr(expr.start), self._infer_expr_type(expr.start), "Int")
            e = self._coerce_cpp(self._emit_expr(expr.end), self._infer_expr_type(expr.end), "Int")
            inc = "true" if expr.inclusive else "false"
            return f"obs_rt::make_range({s}, {e}, {inc})"

        if isinstance(expr, CastExpr):
            inner = self._emit_expr(expr.expr)
            target = normalize_type(expr.target_type)
            act = self._infer_expr_type(expr.expr)
            if target in INTEGER_TYPES:
                if act == "String":
                    return f"std::stoll({inner})"
                if act == "Any":
                    return f"({inner}).as_int()"
                return f"static_cast<int64_t>({inner})"
            if target in FLOAT_TYPES:
                if act == "String":
                    return f"std::stod({inner})"
                if act == "Any":
                    return f"({inner}).as_float()"
                return f"static_cast<double>({inner})"
            if target == "String":
                return f"obs_rt::to_str({inner})"
            if target == "Bool":
                return self._emit_bool_expr(expr.expr)
            return inner

        if isinstance(expr, TryPropagateExpr):
            inner = self._emit_expr(expr.expr)
            return f"obs_rt::obs_unwrap({inner})"

        if isinstance(expr, SpawnExpr):
            inner = expr.expr
            res_t = self._infer_expr_type(inner)
            cpp_res = self._obs_to_cpp_type(res_t)
            if cpp_res == "void":
                return (
                    f"std::make_shared<obs_rt::ObsTask<int64_t>>("
                    f"std::async(std::launch::async, [=]() -> int64_t {{ {self._emit_expr(inner)}; return 0; }}))"
                )
            return (
                f"std::make_shared<obs_rt::ObsTask<{cpp_res}>>("
                f"std::async(std::launch::async, [=]() -> {cpp_res} {{ return {self._emit_expr(inner)}; }}))"
            )

        if isinstance(expr, AwaitExpr):
            inner = self._emit_expr(expr.expr)
            it = self._infer_expr_type(expr.expr)
            if it.startswith("Task"):
                return f"({inner})->await_value()"
            return inner

        if isinstance(expr, UnaryExpr):
            op = expr.operator
            inner = self._emit_expr(expr.operand)
            if op == "not":
                return f"(!{self._emit_bool_expr(expr.operand)})"
            return f"({op}{inner})"

        if isinstance(expr, BinaryExpr):
            op = expr.operator
            lt = self._infer_expr_type(expr.left)
            rt = self._infer_expr_type(expr.right)
            l_cpp = self._emit_expr(expr.left)
            r_cpp = self._emit_expr(expr.right)

            if op == "and":
                return f"({self._emit_bool_expr(expr.left)} && {self._emit_bool_expr(expr.right)})"
            if op == "or":
                return f"({self._emit_bool_expr(expr.left)} || {self._emit_bool_expr(expr.right)})"
            if op == "**":
                if lt in INTEGER_TYPES and rt in INTEGER_TYPES:
                    return f"static_cast<int64_t>(std::pow(static_cast<double>({l_cpp}), static_cast<double>({r_cpp})))"
                return f"std::pow(static_cast<double>({l_cpp}), static_cast<double>({r_cpp}))"
            if op == "/":
                if lt in INTEGER_TYPES and rt in INTEGER_TYPES:
                    return f"obs_rt::safe_div_int({l_cpp}, {r_cpp})"
                if lt == "Any" or rt == "Any":
                    return f"(obs_rt::ObsValue({l_cpp}) / obs_rt::ObsValue({r_cpp}))"
                return f"obs_rt::safe_div_float(static_cast<double>({l_cpp}), static_cast<double>({r_cpp}))"
            if op == "%":
                return f"obs_rt::safe_mod_int({self._coerce_cpp(l_cpp, lt, 'Int')}, {self._coerce_cpp(r_cpp, rt, 'Int')})"
            if op == "+" and (lt == "String" or rt == "String"):
                return f"(obs_rt::to_str({l_cpp}) + obs_rt::to_str({r_cpp}))"
            if lt == "Any" or rt == "Any":
                if op in ("+", "-", "*"):
                    return f"(obs_rt::ObsValue({l_cpp}) {op} obs_rt::ObsValue({r_cpp}))"
                if op in ("==", "!="):
                    return f"(obs_rt::ObsValue({l_cpp}) {op} obs_rt::ObsValue({r_cpp}))"
                if op in ("<", "<=", ">", ">="):
                    return f"(obs_rt::ObsValue({l_cpp}).as_float() {op} obs_rt::ObsValue({r_cpp}).as_float())"
            return f"({l_cpp} {op} {r_cpp})"

        if isinstance(expr, ListExpr):
            if not expr.elements:
                return "std::vector<obs_rt::ObsValue>{}"
            et = self._infer_expr_type(expr.elements[0])
            cpp_et = self._obs_to_cpp_type(et)
            elems = ", ".join(
                self._coerce_cpp(self._emit_expr(e), self._infer_expr_type(e), et)
                for e in expr.elements
            )
            return f"std::vector<{cpp_et}>{{{elems}}}"

        if isinstance(expr, MemberExpr):
            obj_cpp = self._emit_expr(expr.object_expr)
            ot = self._infer_expr_type(expr.object_expr)
            if ot == "Channel" and expr.property_name == "len":
                return f"({obj_cpp})->len()"
            if ot.startswith("Task") and expr.property_name == "done":
                return f"({obj_cpp})->done()"
            return f"({obj_cpp}).{_safe_ident(expr.property_name)}"

        if isinstance(expr, IndexExpr):
            obj_cpp = self._emit_expr(expr.object_expr)
            idx_cpp = self._emit_expr(expr.index_expr)
            ot = self._infer_expr_type(expr.object_expr)
            if ot == "String":
                return f"std::string(1, ({obj_cpp}).at(static_cast<size_t>({idx_cpp})))"
            if ot == "Map" or ot.startswith("Map["):
                return f"obs_rt::map_get({obj_cpp}, obs_rt::to_str({idx_cpp}))"
            return f"({obj_cpp}).at(static_cast<size_t>({idx_cpp}))"

        if isinstance(expr, CallExpr):
            return self._emit_call(expr)

        return "obs_rt::ObsValue()"

    def _emit_call(self, expr: CallExpr) -> str:
        if not isinstance(expr.callee, IdentifierExpr):
            args_s = ", ".join(self._emit_expr(a.value) for a in expr.args)
            return f"{self._emit_expr(expr.callee)}({args_s})"

        name = expr.callee.name
        raw_args = [self._emit_expr(a.value) for a in expr.args]
        arg_types = [self._infer_expr_type(a.value) for a in expr.args]

        if name in ("print", "show"):
            return f"obs_rt::obs_show({', '.join(raw_args)})"
        if name == "str":
            return f"obs_rt::to_str({raw_args[0]})"
        if name == "int":
            if arg_types[0] == "String":
                return f"std::stoll({raw_args[0]})"
            if arg_types[0] == "Any":
                return f"({raw_args[0]}).as_int()"
            return f"static_cast<int64_t>({raw_args[0]})"
        if name == "float":
            if arg_types[0] == "String":
                return f"std::stod({raw_args[0]})"
            if arg_types[0] == "Any":
                return f"({raw_args[0]}).as_float()"
            return f"static_cast<double>({raw_args[0]})"
        if name == "bool":
            return self._emit_bool_expr(expr.args[0].value)
        if name == "len":
            return f"obs_rt::obs_len({raw_args[0]})"
        if name == "abs":
            return f"std::abs({raw_args[0]})"
        if name == "sqrt":
            return f"std::sqrt(static_cast<double>({raw_args[0]}))"
        if name == "sin":
            return f"std::sin(static_cast<double>({raw_args[0]}))"
        if name == "cos":
            return f"std::cos(static_cast<double>({raw_args[0]}))"
        if name == "floor":
            return f"static_cast<int64_t>(std::floor(static_cast<double>({raw_args[0]})))"
        if name == "ceil":
            return f"static_cast<int64_t>(std::ceil(static_cast<double>({raw_args[0]})))"
        if name == "round":
            return f"static_cast<int64_t>(std::llround(static_cast<double>({raw_args[0]})))"
        if name == "pow":
            return f"std::pow(static_cast<double>({raw_args[0]}), static_cast<double>({raw_args[1]}))"
        if name == "log":
            return f"std::log(static_cast<double>({raw_args[0]}))"
        if name == "pi":
            return "double(3.14159265358979323846)"
        if name == "min":
            return f"std::min({raw_args[0]}, {raw_args[1]})"
        if name == "max":
            return f"std::max({raw_args[0]}, {raw_args[1]})"
        if name == "range":
            if len(raw_args) == 1:
                return f"obs_rt::make_range(0, {raw_args[0]}, false)"
            return f"obs_rt::make_range({raw_args[0]}, {raw_args[1]}, false)"
        if name == "Ok":
            return f"obs_rt::make_ok(obs_rt::ObsValue({raw_args[0]}))"
        if name == "Err":
            return f"obs_rt::make_err(obs_rt::to_str({raw_args[0]}))"
        if name == "Some":
            return f"obs_rt::make_some(obs_rt::ObsValue({raw_args[0]}))"
        if name == "is_ok":
            return f"({raw_args[0]}).ok"
        if name == "is_err":
            return f"(!({raw_args[0]}).ok)"
        if name == "is_some":
            return f"({raw_args[0]}).has_value"
        if name == "is_none":
            return f"(!({raw_args[0]}).has_value)"
        if name == "unwrap":
            return f"obs_rt::obs_unwrap({raw_args[0]})"
        if name == "unwrap_or":
            return f"obs_rt::obs_unwrap_or({raw_args[0]}, obs_rt::ObsValue({raw_args[1]}))"
        if name in ("text_upper", "text_lower", "text_trim", "text_contains", "text_replace"):
            return f"obs_rt::{name}({', '.join(raw_args)})"
        if name == "list_push":
            return f"(([&](auto& v, auto x) -> auto& {{ v.push_back(std::move(x)); return v; }})({raw_args[0]}, {raw_args[1]}))"
        if name in ("map_new", "map_has", "map_len"):
            return f"obs_rt::{name}({', '.join(raw_args)})"
        if name == "map_set":
            return f"obs_rt::map_set({raw_args[0]}, obs_rt::to_str({raw_args[1]}), obs_rt::ObsValue({raw_args[2]}))"
        if name == "map_get":
            return f"obs_rt::map_get({raw_args[0]}, obs_rt::to_str({raw_args[1]}))"
        if name in ("channel_new", "channel_recv", "channel_len", "sleep_ms"):
            return f"obs_rt::{name}({', '.join(raw_args)})"
        if name == "channel_send":
            return f"obs_rt::channel_send({raw_args[0]}, obs_rt::ObsValue({raw_args[1]}))"
        if name == "task_await":
            return f"({raw_args[0]})->await_value()"
        if name in ("io_read_text", "io_write_text", "io_file_exists"):
            return f"obs_rt::{name}({', '.join(raw_args)})"
        if name in ("assert_eq", "assert_true"):
            return f"obs_rt::{name}({', '.join(raw_args)})"

        # User struct constructor (supports positional + named args!)
        if name in self.types:
            td = self.types[name]
            ordered: List[str] = []
            by_name = {a.name: a.value for a in expr.args if a.name is not None}
            pos_vals = [a.value for a in expr.args if a.name is None]
            pos_i = 0
            for f in td.fields:
                if f.name in by_name:
                    val_node = by_name[f.name]
                elif pos_i < len(pos_vals):
                    val_node = pos_vals[pos_i]
                    pos_i += 1
                else:
                    ordered.append("{}")
                    continue
                ordered.append(
                    self._coerce_cpp(
                        self._emit_expr(val_node),
                        self._infer_expr_type(val_node),
                        f.type_annotation,
                    )
                )
            return f"{_safe_ident(name)}{{{', '.join(ordered)}}}"

        # User function call (supports named args & default values!)
        if name in self.functions:
            fn = self.functions[name]
            ptypes = self.fn_param_types[name]
            by_name = {a.name: a.value for a in expr.args if a.name is not None}
            pos_vals = [a.value for a in expr.args if a.name is None]
            pos_i = 0
            ordered_args: List[str] = []
            for p, pt in zip(fn.params, ptypes):
                if p.name in by_name:
                    val_node = by_name[p.name]
                elif pos_i < len(pos_vals):
                    val_node = pos_vals[pos_i]
                    pos_i += 1
                elif p.default_value is not None:
                    val_node = p.default_value
                else:
                    ordered_args.append("{}")
                    continue
                ordered_args.append(
                    self._coerce_cpp(
                        self._emit_expr(val_node),
                        self._infer_expr_type(val_node),
                        pt,
                    )
                )
            return f"{_safe_ident(name)}({', '.join(ordered_args)})"

        return f"{_safe_ident(name)}({', '.join(raw_args)})"


def emit_cpp_source(program: Program) -> str:
    """Emits complete standalone C++20 source code for an OBSTACLE Program AST."""
    return NativeAOTCompiler().generate_cpp(program)


def compile_program_to_native(
    program: Program,
    output_path: str,
    opt_level: str = "O3",
    keep_cpp: bool = False,
) -> NativeBuildResult:
    """Compiles an OBSTACLE Program AST into a standalone native ELF executable."""
    compiler = shutil.which("g++") or shutil.which("clang++")
    if not compiler:
        raise ObstacleError(
            "Native AOT compilation requires 'g++' or 'clang++' on PATH",
            stage="NativeCodegen",
            suggestion="Install g++ (e.g. apt install g++) or run with the OBIR VM.",
        )

    valid_opts = {"O0", "O1", "O2", "O3"}
    if opt_level not in valid_opts:
        raise ObstacleError(
            f"Invalid optimization level '{opt_level}' (expected one of O0, O1, O2, O3)",
            stage="NativeCodegen",
        )

    cpp_source = emit_cpp_source(program)
    out_abs = str(Path(output_path).resolve())
    Path(out_abs).parent.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="obstacle_aot_") as tmp_dir:
        cpp_path = os.path.join(tmp_dir, "module.cpp")
        Path(cpp_path).write_text(cpp_source, encoding="utf-8")

        if keep_cpp:
            Path(out_abs + ".cpp").write_text(cpp_source, encoding="utf-8")

        cmd = [
            compiler,
            "-std=c++20",
            f"-{opt_level}",
            "-pthread",
            cpp_path,
            "-o",
            out_abs,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise ObstacleError(
                f"Native C++20 AOT compilation failed:\n{proc.stderr.strip()}",
                stage="NativeCodegen",
            )

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    size_bytes = os.path.getsize(out_abs)
    return NativeBuildResult(
        binary_path=out_abs,
        cpp_source=cpp_source,
        compile_time_ms=elapsed_ms,
        binary_size_bytes=size_bytes,
        opt_level=opt_level,
        compiler_used=os.path.basename(compiler),
    )


# ---------------------------------------------------------------------------
# Textual LLVM IR (.ll) Emitter
# ---------------------------------------------------------------------------

class LLVMIRGenerator:
    """Emits valid, inspectable SSA textual LLVM IR (`.ll`) from an OBSTACLE Program AST."""

    def __init__(self) -> None:
        self.reg_counter = 0
        self.label_counter = 0
        self.str_constants: List[Tuple[str, str, int]] = []
        self.fn_ret_types: Dict[str, str] = {}
        self.var_slots: Dict[str, Tuple[str, str]] = {}  # name -> (slot_reg, llvm_type)

    def _new_reg(self) -> str:
        self.reg_counter += 1
        return f"%r{self.reg_counter}"

    def _new_label(self, prefix: str) -> str:
        self.label_counter += 1
        return f"{prefix}_{self.label_counter}"

    def _intern_str(self, s: str) -> Tuple[str, int]:
        name = f"@.str.{len(self.str_constants)}"
        escaped = s.replace("\\", "\\5C").replace('"', "\\22").replace("\n", "\\0A") + "\\00"
        byte_len = len(s.encode("utf-8")) + 1
        self.str_constants.append((name, escaped, byte_len))
        return name, byte_len

    def _llvm_type(self, obs_type: str) -> str:
        t = normalize_type(obs_type)
        if t in INTEGER_TYPES:
            return "i64"
        if t in FLOAT_TYPES:
            return "double"
        if t == "Bool":
            return "i1"
        if t == "String":
            return "i8*"
        if t == "Void":
            return "void"
        return "i64"

    def generate(self, program: Program) -> str:
        mod_name = program.module_decl.name if program.module_decl else "Main"
        fns: List[FnDecl] = [s for s in program.statements if isinstance(s, FnDecl)]
        top_stmts: List[ASTNode] = [s for s in program.statements if not isinstance(s, (FnDecl, TypeDecl))]

        for fn in fns:
            self.fn_ret_types[fn.name] = self._llvm_type(fn.return_type if fn.return_type_explicit else "Int")

        fn_blocks: List[str] = []
        for fn in fns:
            fn_blocks.append(self._emit_function(fn))

        main_block = self._emit_main(top_stmts)

        header = [
            f'; ModuleID = "{mod_name}"',
            f'source_filename = "{mod_name}.obs"',
            'target triple = "x86_64-pc-linux-gnu"',
            "",
            'declare i32 @printf(i8*, ...)',
            '@.fmt_int = private unnamed_addr constant [6 x i8] c"%lld\\0A\\00", align 1',
            '@.fmt_flt = private unnamed_addr constant [4 x i8] c"%g\\0A\\00", align 1',
            '@.fmt_str = private unnamed_addr constant [4 x i8] c"%s\\0A\\00", align 1',
        ]
        for cname, escaped, blen in self.str_constants:
            header.append(f'{cname} = private unnamed_addr constant [{blen} x i8] c"{escaped}", align 1')
        header.append("")

        return "\n".join(header + fn_blocks + [main_block]) + "\n"

    def _emit_function(self, fn: FnDecl) -> str:
        self.reg_counter = 0
        self.var_slots = {}
        ret_t = self.fn_ret_types[fn.name]
        param_sig = ", ".join(f"{self._llvm_type(p.type_annotation)} %{p.name}.arg" for p in fn.params)
        lines = [f"define {ret_t} @{fn.name}({param_sig}) {{", "entry:"]
        for p in fn.params:
            pt = self._llvm_type(p.type_annotation)
            slot = f"%{p.name}.addr"
            lines.append(f"  {slot} = alloca {pt}")
            lines.append(f"  store {pt} %{p.name}.arg, {pt}* {slot}")
            self.var_slots[p.name] = (slot, pt)

        terminated = False
        for s in fn.body:
            if self._emit_stmt(s, lines, ret_t):
                terminated = True
        if not terminated:
            if ret_t == "void":
                lines.append("  ret void")
            elif ret_t == "double":
                lines.append("  ret double 0.0")
            elif ret_t == "i1":
                lines.append("  ret i1 0")
            else:
                lines.append(f"  ret {ret_t} 0")
        lines.append("}")
        lines.append("")
        return "\n".join(lines)

    def _emit_main(self, stmts: List[ASTNode]) -> str:
        self.reg_counter = 0
        self.var_slots = {}
        lines = ["define i32 @main() {", "entry:"]
        for s in stmts:
            self._emit_stmt(s, lines, "i32")
        lines.append("  ret i32 0")
        lines.append("}")
        return "\n".join(lines)

    def _emit_stmt(self, node: ASTNode, lines: List[str], ret_t: str) -> bool:
        if isinstance(node, VarDecl):
            val_reg, val_t = self._emit_expr(node.initializer, lines)
            if node.is_reassignment and node.name in self.var_slots:
                slot, slot_t = self.var_slots[node.name]
                lines.append(f"  store {slot_t} {val_reg}, {slot_t}* {slot}")
                return False
            slot = self._new_reg()
            lines.append(f"  {slot} = alloca {val_t}")
            lines.append(f"  store {val_t} {val_reg}, {val_t}* {slot}")
            self.var_slots[node.name] = (slot, val_t)
            return False

        if isinstance(node, AssignStmt) and isinstance(node.target, IdentifierExpr):
            val_reg, val_t = self._emit_expr(node.value, lines)
            if node.target.name in self.var_slots:
                slot, slot_t = self.var_slots[node.target.name]
                if node.operator == "=":
                    lines.append(f"  store {slot_t} {val_reg}, {slot_t}* {slot}")
                else:
                    cur = self._new_reg()
                    upd = self._new_reg()
                    lines.append(f"  {cur} = load {slot_t}, {slot_t}* {slot}")
                    op_map = {"+=": "add", "-=": "sub", "*=": "mul", "/=": "sdiv"}
                    ir_op = op_map.get(node.operator, "add")
                    if slot_t == "double":
                        ir_op = "f" + ir_op.replace("sdiv", "div")
                    lines.append(f"  {upd} = {ir_op} {slot_t} {cur}, {val_reg}")
                    lines.append(f"  store {slot_t} {upd}, {slot_t}* {slot}")
            return False

        if isinstance(node, IfStmt):
            end_lbl = self._new_label("endif")
            for idx, br in enumerate(node.branches):
                then_lbl = self._new_label(f"then_{idx}")
                next_lbl = self._new_label(f"else_{idx}")
                cond_r, cond_t = self._emit_expr(br.condition, lines)
                if cond_t != "i1":
                    cmp_r = self._new_reg()
                    lines.append(f"  {cmp_r} = icmp ne {cond_t} {cond_r}, 0")
                    cond_r = cmp_r
                lines.append(f"  br i1 {cond_r}, label %{then_lbl}, label %{next_lbl}")
                lines.append(f"{then_lbl}:")
                br_term = False
                for s in br.body:
                    if self._emit_stmt(s, lines, ret_t):
                        br_term = True
                if not br_term:
                    lines.append(f"  br label %{end_lbl}")
                lines.append(f"{next_lbl}:")
            if node.else_body:
                else_term = False
                for s in node.else_body:
                    if self._emit_stmt(s, lines, ret_t):
                        else_term = True
                if not else_term:
                    lines.append(f"  br label %{end_lbl}")
            else:
                lines.append(f"  br label %{end_lbl}")
            lines.append(f"{end_lbl}:")
            return False

        if isinstance(node, WhileStmt):
            cond_lbl = self._new_label("while_cond")
            body_lbl = self._new_label("while_body")
            end_lbl = self._new_label("while_end")
            lines.append(f"  br label %{cond_lbl}")
            lines.append(f"{cond_lbl}:")
            cond_r, cond_t = self._emit_expr(node.condition, lines)
            if cond_t != "i1":
                cmp_r = self._new_reg()
                lines.append(f"  {cmp_r} = icmp ne {cond_t} {cond_r}, 0")
                cond_r = cmp_r
            lines.append(f"  br i1 {cond_r}, label %{body_lbl}, label %{end_lbl}")
            lines.append(f"{body_lbl}:")
            for s in node.body:
                self._emit_stmt(s, lines, ret_t)
            lines.append(f"  br label %{cond_lbl}")
            lines.append(f"{end_lbl}:")
            return False

        if isinstance(node, ReturnStmt):
            if node.value is None or ret_t == "void":
                lines.append("  ret void")
            else:
                val_reg, val_t = self._emit_expr(node.value, lines)
                lines.append(f"  ret {val_t} {val_reg}")
            return True

        if isinstance(node, ExprStmt):
            self._emit_expr(node.expression, lines)
            return False

        return False

    def _emit_expr(self, expr: ASTNode, lines: List[str]) -> Tuple[str, str]:
        if isinstance(expr, LiteralExpr):
            if expr.literal_type == "Int":
                return str(int(expr.value)), "i64"
            if expr.literal_type == "Float64":
                return repr(float(expr.value)), "double"
            if expr.literal_type == "Bool":
                return ("1" if expr.value else "0"), "i1"
            if expr.literal_type == "String":
                cname, blen = self._intern_str(str(expr.value))
                ptr = self._new_reg()
                lines.append(f"  {ptr} = getelementptr inbounds [{blen} x i8], [{blen} x i8]* {cname}, i64 0, i64 0")
                return ptr, "i8*"

        if isinstance(expr, IdentifierExpr):
            if expr.name in self.var_slots:
                slot, slot_t = self.var_slots[expr.name]
                r = self._new_reg()
                lines.append(f"  {r} = load {slot_t}, {slot_t}* {slot}")
                return r, slot_t
            return "0", "i64"

        if isinstance(expr, OwnershipExpr):
            return self._emit_expr(expr.operand, lines)

        if isinstance(expr, UnaryExpr):
            r, t = self._emit_expr(expr.operand, lines)
            out = self._new_reg()
            if expr.operator == "-":
                if t == "double":
                    lines.append(f"  {out} = fneg double {r}")
                else:
                    lines.append(f"  {out} = sub i64 0, {r}")
                return out, t
            if expr.operator == "not":
                lines.append(f"  {out} = xor i1 {r}, true")
                return out, "i1"
            return r, t

        if isinstance(expr, BinaryExpr):
            lr, lt = self._emit_expr(expr.left, lines)
            rr, rt = self._emit_expr(expr.right, lines)
            out = self._new_reg()
            op = expr.operator
            if op in ("==", "!=", "<", "<=", ">", ">="):
                if lt == "double" or rt == "double":
                    fcmp = {"==": "oeq", "!=": "one", "<": "olt", "<=": "ole", ">": "ogt", ">=": "oge"}[op]
                    lines.append(f"  {out} = fcmp {fcmp} double {lr}, {rr}")
                else:
                    icmp = {"==": "eq", "!=": "ne", "<": "slt", "<=": "sle", ">": "sgt", ">=": "sge"}[op]
                    lines.append(f"  {out} = icmp {icmp} {lt} {lr}, {rr}")
                return out, "i1"
            if op in ("+", "-", "*", "/", "%"):
                if lt == "double" or rt == "double":
                    fop = {"+": "fadd", "-": "fsub", "*": "fmul", "/": "fdiv", "%": "frem"}[op]
                    lines.append(f"  {out} = {fop} double {lr}, {rr}")
                    return out, "double"
                iop = {"+": "add", "-": "sub", "*": "mul", "/": "sdiv", "%": "srem"}[op]
                lines.append(f"  {out} = {iop} i64 {lr}, {rr}")
                return out, "i64"
            return lr, lt

        if isinstance(expr, CallExpr) and isinstance(expr.callee, IdentifierExpr):
            cname = expr.callee.name
            if cname in ("show", "print") and expr.args:
                vr, vt = self._emit_expr(expr.args[0].value, lines)
                fmt_ptr = self._new_reg()
                if vt == "i8*":
                    lines.append(f"  {fmt_ptr} = getelementptr inbounds [4 x i8], [4 x i8]* @.fmt_str, i64 0, i64 0")
                    lines.append(f"  call i32 (i8*, ...) @printf(i8* {fmt_ptr}, i8* {vr})")
                elif vt == "double":
                    lines.append(f"  {fmt_ptr} = getelementptr inbounds [4 x i8], [4 x i8]* @.fmt_flt, i64 0, i64 0")
                    lines.append(f"  call i32 (i8*, ...) @printf(i8* {fmt_ptr}, double {vr})")
                else:
                    lines.append(f"  {fmt_ptr} = getelementptr inbounds [6 x i8], [6 x i8]* @.fmt_int, i64 0, i64 0")
                    lines.append(f"  call i32 (i8*, ...) @printf(i8* {fmt_ptr}, i64 {vr})")
                return "0", "i64"

            evaluated = [self._emit_expr(a.value, lines) for a in expr.args]
            arg_str = ", ".join(f"{t} {r}" for r, t in evaluated)
            ret_t = self.fn_ret_types.get(cname, "i64")
            if ret_t == "void":
                lines.append(f"  call void @{cname}({arg_str})")
                return "0", "i64"
            res = self._new_reg()
            lines.append(f"  {res} = call {ret_t} @{cname}({arg_str})")
            return res, ret_t

        return "0", "i64"


def emit_llvm_ir(program: Program) -> str:
    """Emits textual LLVM IR (.ll) for an OBSTACLE Program AST."""
    return LLVMIRGenerator().generate(program)
