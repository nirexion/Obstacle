#include "obstacle_vm.hpp"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdlib>
#include <iomanip>
#include <sstream>
#include <stdexcept>
#include <unordered_set>

namespace obstacle::vm {

namespace {

struct VMRuntimeException : public std::runtime_error {
    ObsStatusCode code;
    VMRuntimeException(ObsStatusCode c, const std::string& msg)
        : std::runtime_error(msg), code(c) {}
};

struct ObstacleRaisedException : public std::runtime_error {
    Value error_val;
    int line;
    int col;
    ObstacleRaisedException(Value err, int ln, int cl)
        : std::runtime_error(err.format()), error_val(std::move(err)), line(ln), col(cl) {}
};

std::string json_escape(const std::string& s) {
    std::ostringstream oss;
    for (unsigned char c : s) {
        switch (c) {
            case '"':  oss << "\\\""; break;
            case '\\': oss << "\\\\"; break;
            case '\b': oss << "\\b"; break;
            case '\f': oss << "\\f"; break;
            case '\n': oss << "\\n"; break;
            case '\r': oss << "\\r"; break;
            case '\t': oss << "\\t"; break;
            default:
                if (c < 0x20) {
                    oss << "\\u" << std::hex << std::setw(4) << std::setfill('0') << static_cast<int>(c);
                } else {
                    oss << static_cast<char>(c);
                }
        }
    }
    return oss.str();
}

std::string format_double_clean(double d) {
    if (std::isnan(d)) return "nan";
    if (std::isinf(d)) return d > 0 ? "inf" : "-inf";
    double rounded = std::round(d * 1e6) / 1e6;
    if (std::fabs(rounded - std::round(rounded)) < 1e-9) {
        std::ostringstream oss;
        oss << static_cast<int64_t>(std::llround(rounded)) << ".0";
        return oss.str();
    }
    std::ostringstream oss;
    oss << std::fixed << std::setprecision(6) << rounded;
    std::string s = oss.str();
    while (s.size() > 2 && s.back() == '0' && s[s.size() - 2] != '.') {
        s.pop_back();
    }
    return s;
}

// Minimal self-contained JSON parser for OBIR payloads
enum class JType { Null, Bool, Number, String, Array, Object };

struct JVal {
    JType type = JType::Null;
    bool b = false;
    double num = 0.0;
    int64_t inum = 0;
    std::string str;
    std::vector<JVal> arr;
    std::map<std::string, JVal> obj;
};

class JParser {
public:
    explicit JParser(const std::string& src) : src_(src) {}

    JVal parse() {
        skip_ws();
        if (pos_ >= src_.size()) {
            throw std::runtime_error("Empty JSON input");
        }
        JVal v = parse_val();
        skip_ws();
        return v;
    }

private:
    const std::string& src_;
    size_t pos_ = 0;

    void skip_ws() {
        while (pos_ < src_.size() && std::isspace(static_cast<unsigned char>(src_[pos_]))) {
            ++pos_;
        }
    }

    char peek() const { return pos_ < src_.size() ? src_[pos_] : '\0'; }
    char get() { return pos_ < src_.size() ? src_[pos_++] : '\0'; }

    JVal parse_val() {
        skip_ws();
        char c = peek();
        if (c == '{') return parse_obj();
        if (c == '[') return parse_arr();
        if (c == '"') {
            JVal v;
            v.type = JType::String;
            v.str = parse_str();
            return v;
        }
        if (c == 't' || c == 'f') return parse_bool();
        if (c == 'n') return parse_null();
        if (c == '-' || std::isdigit(static_cast<unsigned char>(c))) return parse_num();
        throw std::runtime_error(std::string("Unexpected JSON token: ") + c);
    }

    std::string parse_str() {
        if (get() != '"') throw std::runtime_error("Expected '\"'");
        std::string out;
        while (pos_ < src_.size()) {
            char c = get();
            if (c == '"') return out;
            if (c == '\\') {
                if (pos_ >= src_.size()) throw std::runtime_error("Untruncated escape");
                char e = get();
                switch (e) {
                    case '"': out.push_back('"'); break;
                    case '\\': out.push_back('\\'); break;
                    case '/': out.push_back('/'); break;
                    case 'b': out.push_back('\b'); break;
                    case 'f': out.push_back('\f'); break;
                    case 'n': out.push_back('\n'); break;
                    case 'r': out.push_back('\r'); break;
                    case 't': out.push_back('\t'); break;
                    case 'u': {
                        if (pos_ + 4 > src_.size()) throw std::runtime_error("Bad unicode escape");
                        std::string hex = src_.substr(pos_, 4);
                        pos_ += 4;
                        unsigned int code = std::stoul(hex, nullptr, 16);
                        out.push_back(static_cast<char>(code));
                        break;
                    }
                    default: out.push_back(e); break;
                }
            } else {
                out.push_back(c);
            }
        }
        throw std::runtime_error("Unterminated JSON string");
    }

    JVal parse_num() {
        size_t start = pos_;
        if (peek() == '-') ++pos_;
        while (pos_ < src_.size() && (std::isdigit(static_cast<unsigned char>(src_[pos_])) ||
                                      src_[pos_] == '.' || src_[pos_] == 'e' ||
                                      src_[pos_] == 'E' || src_[pos_] == '+' || src_[pos_] == '-')) {
            ++pos_;
        }
        std::string sub = src_.substr(start, pos_ - start);
        JVal v;
        v.type = JType::Number;
        v.num = std::stod(sub);
        v.inum = static_cast<int64_t>(std::stoll(sub));
        return v;
    }

    JVal parse_bool() {
        JVal v;
        v.type = JType::Bool;
        if (src_.compare(pos_, 4, "true") == 0) {
            pos_ += 4;
            v.b = true;
            return v;
        }
        if (src_.compare(pos_, 5, "false") == 0) {
            pos_ += 5;
            v.b = false;
            return v;
        }
        throw std::runtime_error("Invalid JSON boolean");
    }

    JVal parse_null() {
        if (src_.compare(pos_, 4, "null") == 0) {
            pos_ += 4;
            return JVal{};
        }
        throw std::runtime_error("Invalid JSON null");
    }

    JVal parse_arr() {
        get(); // '['
        JVal v;
        v.type = JType::Array;
        skip_ws();
        if (peek() == ']') {
            get();
            return v;
        }
        while (true) {
            v.arr.push_back(parse_val());
            skip_ws();
            char c = get();
            if (c == ']') break;
            if (c != ',') throw std::runtime_error("Expected ',' or ']' in array");
        }
        return v;
    }

    JVal parse_obj() {
        get(); // '{'
        JVal v;
        v.type = JType::Object;
        skip_ws();
        if (peek() == '}') {
            get();
            return v;
        }
        while (true) {
            skip_ws();
            std::string key = parse_str();
            skip_ws();
            if (get() != ':') throw std::runtime_error("Expected ':' in object");
            v.obj[key] = parse_val();
            skip_ws();
            char c = get();
            if (c == '}') break;
            if (c != ',') throw std::runtime_error("Expected ',' or '}' in object");
        }
        return v;
    }
};

struct OpcodeRule {
    bool requires_dst;
    size_t min_args;
    size_t max_args;
};

const std::unordered_map<std::string, OpcodeRule>& get_opcode_rules() {
    static const std::unordered_map<std::string, OpcodeRule> rules = {
        {"CONST_INT",    {true,  1, 1}},
        {"CONST_FLOAT",  {true,  1, 1}},
        {"CONST_STR",    {true,  1, 1}},
        {"CONST_BOOL",   {true,  1, 1}},
        {"PARAM",        {true,  1, 1}},
        {"COPY",         {true,  1, 1}},
        {"LET_BIND",     {true,  1, 1}},
        {"MUT_ALLOC",    {true,  1, 1}},
        {"LOAD",         {true,  1, 1}},
        {"STORE",        {true,  1, 1}},
        {"LOAD_VAR",     {true,  1, 1}},
        {"STORE_VAR",    {true,  1, 1}},
        {"PUSH_SCOPE",   {false, 1, 1}},
        {"POP_SCOPE",    {false, 1, 1}},
        {"END_FN",       {false, 1, 1}},
        {"NOOP",         {true,  0, 0}},
        {"UNARY_OP",     {true,  2, 2}},
        {"ADD",          {true,  2, 2}},
        {"SUB",          {true,  2, 2}},
        {"MUL",          {true,  2, 2}},
        {"DIV",          {true,  2, 2}},
        {"MOD",          {true,  2, 2}},
        {"POW",          {true,  2, 2}},
        {"MATMUL",       {true,  2, 2}},
        {"CMP_EQ",       {true,  2, 2}},
        {"CMP_NEQ",      {true,  2, 2}},
        {"CMP_LT",       {true,  2, 2}},
        {"CMP_LTE",      {true,  2, 2}},
        {"CMP_GT",       {true,  2, 2}},
        {"CMP_GTE",      {true,  2, 2}},
        {"AND",          {true,  2, 2}},
        {"OR",           {true,  2, 2}},
        {"NEG",          {true,  1, 1}},
        {"NOT",          {true,  1, 1}},
        {"MAKE_LIST",    {true,  0, 4096}},
        {"LIST_NEW",     {true,  0, 4096}},
        {"TENSOR_NEW",   {true,  1, 1}},
        {"ITER_LEN",     {true,  1, 1}},
        {"INDEX_GET",    {true,  2, 2}},
        {"INDEX_SET",    {true,  2, 2}},
        {"MEMBER_GET",   {true,  2, 2}},
        {"MEMBER_SET",   {true,  2, 2}},
        {"GET_FIELD",    {true,  2, 2}},
        {"SET_FIELD",    {true,  2, 2}},
        {"DEF_TYPE",     {true,  1, 512}},
        {"DECL_STRUCT",  {true,  0, 512}},
        {"DECL_MODEL",   {true,  0, 512}},
        {"DECL_ENGINE",  {true,  1, 512}},
        {"LABEL",        {false, 0, 1}},
        {"JUMP",         {false, 1, 1}},
        {"BRANCH_FALSE", {false, 2, 2}},
        {"BRANCH_TRUE",  {false, 2, 2}},
        {"TRY_BEGIN",    {false, 1, 1}},
        {"TRY_END",      {false, 0, 0}},
        {"LOAD_ERR",     {true,  0, 0}},
        {"RAISE",        {false, 1, 1}},
        {"TRY_UNWRAP",   {true,  1, 1}},
        {"RANGE",        {true,  3, 3}},
        {"CAST",         {true,  2, 2}},
        {"CALL",         {true,  1, 512}},
        {"RET",          {false, 1, 1}},
        {"RET_VOID",     {false, 0, 0}},
        {"HALT",         {false, 0, 0}}
    };
    return rules;
}

std::string extract_obir_json(const std::string& raw) {
    for (const char* marker : {"; === OBIR_JSON_PAYLOAD ===", "; --- OBIR_JSON_PAYLOAD ---", "# --- OBIR JSON PAYLOAD ---"}) {
        size_t pos = raw.find(marker);
        if (pos != std::string::npos) {
            size_t nl = raw.find('\n', pos);
            if (nl != std::string::npos) {
                std::string tail = raw.substr(nl + 1);
                size_t brace = tail.find('{');
                if (brace != std::string::npos) {
                    // Check if lines are prefixed with '#'
                    if (brace > 0 && tail[0] == '#') {
                        std::istringstream iss(tail);
                        std::string line;
                        while (std::getline(iss, line)) {
                            size_t b = line.find('{');
                            if (b != std::string::npos) return line.substr(b);
                        }
                    }
                    return tail.substr(brace);
                }
            }
        }
    }
    size_t first = 0;
    while (first < raw.size() && std::isspace(static_cast<unsigned char>(raw[first]))) {
        ++first;
    }
    if (first < raw.size() && raw[first] == '{') {
        return raw.substr(first);
    }
    return "";
}

bool validate_instruction_stream(const std::vector<OBIRInstruction>& stream,
                                 const std::string& stream_label,
                                 std::string& out_error) {
    const auto& rules = get_opcode_rules();
    std::unordered_set<std::string> defined_labels;
    std::vector<std::pair<std::string, int>> target_labels;

    for (size_t i = 0; i < stream.size(); ++i) {
        const auto& ins = stream[i];
        auto it = rules.find(ins.op);
        if (it == rules.end()) {
            out_error = "[OBIRError] Invalid OBIR opcode '" + ins.op + "' in " + stream_label +
                        " at instruction #" + std::to_string(i);
            return false;
        }
        const auto& rule = it->second;
        if (ins.op == "LABEL") {
            std::string lbl = ins.has_dst ? ins.dst : (ins.args.empty() ? "" : ins.args[0]);
            if (lbl.empty()) {
                out_error = "[OBIRError] LABEL instruction missing label identifier in " + stream_label;
                return false;
            }
            if (!defined_labels.insert(lbl).second) {
                out_error = "[OBIRError] Duplicate label '" + lbl + "' in " + stream_label;
                return false;
            }
            continue;
        }
        if (rule.requires_dst && (!ins.has_dst || ins.dst.empty())) {
            out_error = "[OBIRError] Opcode '" + ins.op + "' requires a non-empty destination 'dst' in " + stream_label;
            return false;
        }
        if (!rule.requires_dst && ins.has_dst) {
            out_error = "[OBIRError] Opcode '" + ins.op + "' must have dst=null in " + stream_label;
            return false;
        }
        if (ins.args.size() < rule.min_args || ins.args.size() > rule.max_args) {
            out_error = "[OBIRError] Opcode '" + ins.op + "' has invalid operand count " +
                        std::to_string(ins.args.size()) + " in " + stream_label;
            return false;
        }

        if (ins.op == "CONST_INT") {
            try {
                size_t idx = 0;
                std::stoll(ins.args[0], &idx, 10);
                if (idx != ins.args[0].size()) throw std::runtime_error("trailing");
            } catch (...) {
                out_error = "[OBIRError] Invalid integer literal '" + ins.args[0] + "' in CONST_INT";
                return false;
            }
        } else if (ins.op == "CONST_FLOAT") {
            try {
                size_t idx = 0;
                std::stod(ins.args[0], &idx);
                if (idx != ins.args[0].size()) throw std::runtime_error("trailing");
            } catch (...) {
                out_error = "[OBIRError] Invalid float literal '" + ins.args[0] + "' in CONST_FLOAT";
                return false;
            }
        } else if (ins.op == "CONST_BOOL") {
            if (ins.args[0] != "true" && ins.args[0] != "false" &&
                ins.args[0] != "True" && ins.args[0] != "False") {
                out_error = "[OBIRError] Invalid boolean literal '" + ins.args[0] + "' in CONST_BOOL";
                return false;
            }
        } else if (ins.op == "JUMP" || ins.op == "TRY_BEGIN") {
            target_labels.push_back({ins.args[0], ins.line});
        } else if (ins.op == "BRANCH_FALSE" || ins.op == "BRANCH_TRUE") {
            target_labels.push_back({ins.args[1], ins.line});
        }
    }

    for (const auto& [lbl, ln] : target_labels) {
        if (defined_labels.find(lbl) == defined_labels.end()) {
            out_error = "[OBIRError] Unresolved jump target label '" + lbl + "' in " + stream_label +
                        " (line " + std::to_string(ln) + ")";
            return false;
        }
    }
    return true;
}

std::vector<OBIRInstruction> parse_instructions_array(const JVal& arr_val, std::string& out_error) {
    std::vector<OBIRInstruction> result;
    if (arr_val.type != JType::Array) {
        out_error = "[OBIRError] Expected array of instructions";
        return result;
    }
    for (const auto& item : arr_val.arr) {
        if (item.type != JType::Object) {
            out_error = "[OBIRError] Instruction entry must be a JSON object";
            return {};
        }
        OBIRInstruction ins;
        auto op_it = item.obj.find("op");
        if (op_it == item.obj.end()) op_it = item.obj.find("opcode");
        if (op_it == item.obj.end() || op_it->second.type != JType::String) {
            out_error = "[OBIRError] Instruction missing string 'op'/'opcode' field";
            return {};
        }
        ins.op = op_it->second.str;

        auto dst_it = item.obj.find("dst");
        if (dst_it == item.obj.end()) dst_it = item.obj.find("dest");
        if (dst_it != item.obj.end() && dst_it->second.type == JType::String) {
            ins.has_dst = true;
            ins.dst = dst_it->second.str;
        } else if (dst_it != item.obj.end() && dst_it->second.type != JType::Null) {
            out_error = "[OBIRError] Instruction 'dst'/'dest' must be string or null";
            return {};
        }

        auto args_it = item.obj.find("args");
        if (args_it == item.obj.end()) args_it = item.obj.find("operands");
        if (args_it == item.obj.end() || args_it->second.type != JType::Array) {
            out_error = "[OBIRError] Instruction missing 'args'/'operands' array";
            return {};
        }
        for (const auto& a : args_it->second.arr) {
            if (a.type != JType::String) {
                out_error = "[OBIRError] Instruction 'args' elements must be strings";
                return {};
            }
            ins.args.push_back(a.str);
        }

        auto line_it = item.obj.find("line");
        if (line_it != item.obj.end() && line_it->second.type == JType::Number) {
            ins.line = static_cast<int>(line_it->second.inum);
        }
        auto col_it = item.obj.find("column");
        if (col_it != item.obj.end() && col_it->second.type == JType::Number) {
            ins.column = static_cast<int>(col_it->second.inum);
        }
        result.push_back(std::move(ins));
    }
    return result;
}

} // namespace

// ============================================================================
// Value Helpers
// ============================================================================

Value Value::make_void() { return Value{}; }
Value Value::make_int(int64_t v) { Value val; val.kind = ValueKind::Int; val.int_val = v; return val; }
Value Value::make_float(double v) { Value val; val.kind = ValueKind::Float; val.float_val = v; return val; }
Value Value::make_bool(bool v) { Value val; val.kind = ValueKind::Bool; val.bool_val = v; return val; }
Value Value::make_string(std::string s) { Value val; val.kind = ValueKind::String; val.str_val = std::move(s); return val; }

Value Value::make_list(std::vector<Value> items) {
    Value val;
    val.kind = ValueKind::List;
    val.list_val = std::make_shared<std::vector<Value>>(std::move(items));
    return val;
}

Value Value::make_map(std::map<std::string, Value> entries) {
    Value val;
    val.kind = ValueKind::Map;
    val.map_val = std::make_shared<std::map<std::string, Value>>(std::move(entries));
    return val;
}

Value Value::make_tensor_1d(std::vector<double> items) {
    Value val;
    val.kind = ValueKind::Tensor;
    val.tensor_val = std::make_shared<TensorData>();
    val.tensor_val->shape = {static_cast<int64_t>(items.size())};
    val.tensor_val->flat = std::move(items);
    return val;
}

Value Value::make_tensor_2d(int64_t rows, int64_t cols, std::vector<double> flat) {
    Value val;
    val.kind = ValueKind::Tensor;
    val.tensor_val = std::make_shared<TensorData>();
    val.tensor_val->shape = {rows, cols};
    val.tensor_val->flat = std::move(flat);
    return val;
}

Value Value::make_struct(std::string type_name, std::string kind,
                         std::vector<std::string> field_order,
                         std::map<std::string, Value> fields) {
    Value val;
    val.kind = ValueKind::Struct;
    val.struct_val = std::make_shared<StructData>();
    val.struct_val->type_name = std::move(type_name);
    val.struct_val->kind = std::move(kind);
    val.struct_val->field_order = std::move(field_order);
    val.struct_val->fields = std::move(fields);
    return val;
}

double Value::as_number() const {
    if (kind == ValueKind::Int) return static_cast<double>(int_val);
    if (kind == ValueKind::Float) return float_val;
    if (kind == ValueKind::Bool) return bool_val ? 1.0 : 0.0;
    return 0.0;
}

bool Value::is_truthy() const {
    switch (kind) {
        case ValueKind::Void: return false;
        case ValueKind::Bool: return bool_val;
        case ValueKind::Int: return int_val != 0;
        case ValueKind::Float: return float_val != 0.0;
        case ValueKind::String: return !str_val.empty();
        case ValueKind::List: return list_val && !list_val->empty();
        case ValueKind::Map: return map_val && !map_val->empty();
        case ValueKind::Tensor: return tensor_val && !tensor_val->flat.empty();
        case ValueKind::Struct: return true;
    }
    return false;
}

std::string Value::format() const {
    switch (kind) {
        case ValueKind::Void:
            return "Void";
        case ValueKind::Bool:
            return bool_val ? "true" : "false";
        case ValueKind::Int:
            return std::to_string(int_val);
        case ValueKind::Float:
            return format_double_clean(float_val);
        case ValueKind::String:
            return str_val;
        case ValueKind::List: {
            std::ostringstream oss;
            oss << "[";
            if (list_val) {
                for (size_t i = 0; i < list_val->size(); ++i) {
                    if (i > 0) oss << ", ";
                    oss << (*list_val)[i].format();
                }
            }
            oss << "]";
            return oss.str();
        }
        case ValueKind::Map: {
            std::ostringstream oss;
            oss << "{";
            if (map_val) {
                size_t i = 0;
                for (const auto& [k, v] : *map_val) {
                    if (i++ > 0) oss << ", ";
                    oss << "\"" << k << "\": " << v.format();
                }
            }
            oss << "}";
            return oss.str();
        }
        case ValueKind::Tensor: {
            if (!tensor_val) return "Tensor([])";
            std::ostringstream oss;
            oss << "Tensor([";
            for (size_t i = 0; i < tensor_val->flat.size(); ++i) {
                if (i > 0) oss << ", ";
                double d = tensor_val->flat[i];
                if (std::fabs(d - std::round(d)) < 1e-9) {
                    oss << static_cast<int64_t>(std::llround(d));
                } else {
                    oss << format_double_clean(d);
                }
            }
            oss << "])";
            return oss.str();
        }
        case ValueKind::Struct: {
            if (!struct_val) return "Struct()";
            std::ostringstream oss;
            oss << struct_val->type_name << "(";
            const auto& order = struct_val->field_order;
            if (!order.empty()) {
                for (size_t i = 0; i < order.size(); ++i) {
                    if (i > 0) oss << ", ";
                    const auto& k = order[i];
                    auto it = struct_val->fields.find(k);
                    oss << k << ": " << (it != struct_val->fields.end() ? it->second.format() : "Void");
                }
            } else {
                size_t i = 0;
                for (const auto& [k, v] : struct_val->fields) {
                    if (i++ > 0) oss << ", ";
                    oss << k << ": " << v.format();
                }
            }
            oss << ")";
            return oss.str();
        }
    }
    return "Void";
}

// ============================================================================
// VirtualMachine Implementation
// ============================================================================

VirtualMachine::VirtualMachine() {
    reset_state("<module>");
}

void VirtualMachine::reset_state(const std::string& filename) {
    step_count_ = 0;
    filename_ = filename;
    stdout_lines_.clear();
    stdout_text_.clear();
    execution_json_.clear();
    last_error_.clear();
    active_error_ = Value::make_void();
    struct_layouts_.clear();
    struct_kinds_.clear();
    functions_.clear();
    globals_.clear();
    sim_ticks_ = 0;
    sim_time_sec_ = 0.0;
    deterministic_checksum_ = 0x811c9dc5u;
    next_entity_id_ = 1;
    ecs_entities_.clear();
    audit_log_.clear();
    agent_memories_.clear();
    scenes_.clear();
    has_engine_activity_ = false;

    struct_layouts_["Vec2"] = {"x", "y"};
    struct_kinds_["Vec2"] = "struct";
    struct_layouts_["Vec3"] = {"x", "y", "z"};
    struct_kinds_["Vec3"] = "struct";
    struct_layouts_["Quat"] = {"x", "y", "z", "w"};
    struct_kinds_["Quat"] = "struct";
}

ObsStatusCode VirtualMachine::validate_payload(const std::string& payload,
                                               std::string& out_error,
                                               OBIRModule* out_module) {
    std::string json_text = extract_obir_json(payload);
    if (json_text.empty()) {
        out_error = "[OBIRError] Missing or malformed OBIR JSON payload";
        return OBS_STATUS_OBIR_VALIDATION_ERR;
    }

    JVal root;
    try {
        JParser parser(json_text);
        root = parser.parse();
    } catch (const std::exception& e) {
        out_error = std::string("[OBIRError] JSON parse error: ") + e.what();
        return OBS_STATUS_OBIR_VALIDATION_ERR;
    }

    if (root.type != JType::Object) {
        out_error = "[OBIRError] OBIR root must be a JSON object";
        return OBS_STATUS_OBIR_VALIDATION_ERR;
    }

    auto ver_it = root.obj.find("obir_version");
    std::string ver = (ver_it != root.obj.end() && ver_it->second.type == JType::String)
                          ? ver_it->second.str
                          : "0.1.0";
    if (ver != "0.1.0" && ver != "0.2.0") {
        out_error = "[OBIRError] Unsupported 'obir_version' '" + ver + "'";
        return OBS_STATUS_OBIR_VALIDATION_ERR;
    }

    auto mod_it = root.obj.find("module");
    if (mod_it == root.obj.end()) mod_it = root.obj.find("name");
    if (mod_it == root.obj.end() || mod_it->second.type != JType::String || mod_it->second.str.empty()) {
        out_error = "[OBIRError] Missing or empty 'module'/'name' in OBIR payload";
        return OBS_STATUS_OBIR_VALIDATION_ERR;
    }

    OBIRModule mod;
    mod.obir_version = ver;
    mod.module_name = mod_it->second.str;

    // Parse types if present
    auto types_it = root.obj.find("types");
    if (types_it != root.obj.end() && types_it->second.type == JType::Object) {
        for (const auto& [tname, tval] : types_it->second.obj) {
            if (tval.type == JType::Object) {
                auto fn_it = tval.obj.find("field_names");
                if (fn_it != tval.obj.end() && fn_it->second.type == JType::Array) {
                    std::vector<std::string> fields;
                    for (const auto& f : fn_it->second.arr) {
                        if (f.type == JType::String) fields.push_back(f.str);
                    }
                    struct_layouts_[tname] = std::move(fields);
                    struct_kinds_[tname] = "struct";
                }
            }
        }
    }

    auto fns_it = root.obj.find("functions");
    if (fns_it == root.obj.end() || (fns_it->second.type != JType::Array && fns_it->second.type != JType::Object)) {
        out_error = "[OBIRError] Missing 'functions' in OBIR payload";
        return OBS_STATUS_OBIR_VALIDATION_ERR;
    }

    auto parse_fn_obj = [&](const JVal& fn_val) -> bool {
        if (fn_val.type != JType::Object) {
            out_error = "[OBIRError] Function entry must be a JSON object";
            return false;
        }
        OBIRFunction fn;
        auto name_it = fn_val.obj.find("name");
        if (name_it == fn_val.obj.end() || name_it->second.type != JType::String || name_it->second.str.empty()) {
            out_error = "[OBIRError] Function entry missing 'name'";
            return false;
        }
        fn.name = name_it->second.str;

        auto params_it = fn_val.obj.find("params");
        if (params_it != fn_val.obj.end() && params_it->second.type == JType::Array) {
            for (const auto& p : params_it->second.arr) {
                if (p.type == JType::String) fn.params.push_back(p.str);
            }
        }

        auto defs_it = fn_val.obj.find("param_defaults");
        if (defs_it != fn_val.obj.end() && defs_it->second.type == JType::Array) {
            for (const auto& d : defs_it->second.arr) {
                OBIRParamDefault pd;
                if (d.type == JType::Object) {
                    auto vit = d.obj.find("value");
                    if (vit != d.obj.end()) {
                        pd.has_default = true;
                        const auto& jv = vit->second;
                        if (jv.type == JType::Bool) pd.value = Value::make_bool(jv.b);
                        else if (jv.type == JType::String) pd.value = Value::make_string(jv.str);
                        else if (jv.type == JType::Number) {
                            auto tit = d.obj.find("type");
                            if (tit != d.obj.end() && tit->second.type == JType::String &&
                                (tit->second.str == "Float" || tit->second.str == "Float64" || tit->second.str == "Float32")) {
                                pd.value = Value::make_float(jv.num);
                            } else if (std::fabs(jv.num - static_cast<double>(jv.inum)) > 1e-12) {
                                pd.value = Value::make_float(jv.num);
                            } else {
                                pd.value = Value::make_int(jv.inum);
                            }
                        } else {
                            pd.value = Value::make_void();
                        }
                    }
                }
                fn.param_defaults.push_back(std::move(pd));
            }
        }

        auto ret_it = fn_val.obj.find("return_type");
        if (ret_it != fn_val.obj.end() && ret_it->second.type == JType::String) {
            fn.return_type = ret_it->second.str;
        }

        auto ins_it = fn_val.obj.find("instructions");
        if (ins_it == fn_val.obj.end()) {
            out_error = "[OBIRError] Function '" + fn.name + "' missing 'instructions'";
            return false;
        }
        fn.instructions = parse_instructions_array(ins_it->second, out_error);
        if (!out_error.empty()) return false;

        if (!validate_instruction_stream(fn.instructions, "function @" + fn.name, out_error)) {
            return false;
        }
        mod.functions.push_back(std::move(fn));
        return true;
    };

    if (fns_it->second.type == JType::Array) {
        for (const auto& fn_val : fns_it->second.arr) {
            if (!parse_fn_obj(fn_val)) return OBS_STATUS_OBIR_VALIDATION_ERR;
        }
    } else {
        for (const auto& [_, fn_val] : fns_it->second.obj) {
            if (!parse_fn_obj(fn_val)) return OBS_STATUS_OBIR_VALIDATION_ERR;
        }
    }

    auto top_it = root.obj.find("entry_instructions");
    if (top_it == root.obj.end()) {
        top_it = root.obj.find("instructions");
    }
    if (top_it == root.obj.end()) {
        out_error = "[OBIRError] Missing top-level 'instructions' array in OBIR payload";
        return OBS_STATUS_OBIR_VALIDATION_ERR;
    }
    mod.instructions = parse_instructions_array(top_it->second, out_error);
    if (!out_error.empty()) return OBS_STATUS_OBIR_VALIDATION_ERR;

    if (!validate_instruction_stream(mod.instructions, "module @" + mod.module_name, out_error)) {
        return OBS_STATUS_OBIR_VALIDATION_ERR;
    }

    if (out_module) {
        *out_module = std::move(mod);
    }
    return OBS_STATUS_OK;
}

uint32_t VirtualMachine::update_checksum() {
    uint32_t h = 0x811c9dc5u;
    std::ostringstream oss;
    oss << "ticks:" << sim_ticks_;
    for (const auto& e : ecs_entities_) {
        oss << "|E" << e.id << ":" << e.name << ":"
            << static_cast<int64_t>(std::llround(e.x * 1000.0)) << ","
            << static_cast<int64_t>(std::llround(e.y * 1000.0)) << ","
            << static_cast<int64_t>(std::llround(e.z * 1000.0));
    }
    std::string payload = oss.str();
    for (unsigned char c : payload) {
        h ^= static_cast<uint32_t>(c);
        h = static_cast<uint32_t>(static_cast<uint64_t>(h) * 0x01000193ULL);
    }
    deterministic_checksum_ = h;
    return h;
}

ObsStatusCode VirtualMachine::execute_payload(const std::string& payload, const std::string& filename) {
    reset_state(filename.empty() ? "<module>" : filename);

    OBIRModule mod;
    std::string val_err;
    ObsStatusCode vcode = validate_payload(payload, val_err, &mod);
    if (vcode != OBS_STATUS_OK) {
        last_error_ = val_err;
        return vcode;
    }

    for (const auto& fn : mod.functions) {
        functions_[fn.name] = fn;
    }

    try {
        Value ret = execute_stream(mod.instructions, globals_, {}, true, 0);
        std::ostringstream out_oss;
        for (size_t i = 0; i < stdout_lines_.size(); ++i) {
            if (i > 0) out_oss << "\n";
            out_oss << stdout_lines_[i];
        }
        stdout_text_ = out_oss.str();
        update_checksum();
        execution_json_ = build_execution_json(ret);
        return OBS_STATUS_OK;
    } catch (const ObstacleRaisedException& e) {
        std::string emsg = e.error_val.format();
        if (e.error_val.kind == ValueKind::Struct && e.error_val.struct_val) {
            auto mit = e.error_val.struct_val->fields.find("message");
            if (mit != e.error_val.struct_val->fields.end()) emsg = mit->second.format();
        }
        last_error_ = "[RuntimeError] " + filename_ + ":" + std::to_string(e.line) + ":" +
                      std::to_string(e.col) + ": Unhandled raised error: " + emsg;
        return OBS_STATUS_RUNTIME_ERROR;
    } catch (const VMRuntimeException& e) {
        last_error_ = e.what();
        return e.code;
    } catch (const std::exception& e) {
        last_error_ = std::string("[RuntimeError] ") + filename_ + ":1:1: " + e.what();
        return OBS_STATUS_RUNTIME_ERROR;
    }
}

Value VirtualMachine::execute_stream(const std::vector<OBIRInstruction>& instructions,
                                     std::map<std::string, Value>& local_vars,
                                     const std::vector<Value>& call_args,
                                     bool is_global_scope,
                                     size_t call_depth) {
    if (call_depth > MAX_CALL_DEPTH) {
        throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                 "[RuntimeError] " + filename_ + ":1:1: Maximum recursion depth exceeded");
    }

    std::unordered_map<std::string, size_t> label_map;
    for (size_t i = 0; i < instructions.size(); ++i) {
        if (instructions[i].op == "LABEL") {
            std::string lbl = instructions[i].has_dst
                                  ? instructions[i].dst
                                  : (instructions[i].args.empty() ? "" : instructions[i].args[0]);
            if (!lbl.empty()) {
                label_map[lbl] = i;
            }
        }
    }

    std::unordered_map<std::string, Value> regs;
    std::vector<std::string> try_handlers;
    size_t param_index = 0;

    auto clean_var = [](const std::string& v) -> std::string {
        if (!v.empty() && v[0] == '%') return v.substr(1);
        return v;
    };

    auto get_reg = [&](const std::string& r, int ln, int col) -> Value {
        auto it = regs.find(r);
        if (it != regs.end()) return it->second;
        auto vit = local_vars.find(r);
        if (vit != local_vars.end()) return vit->second;
        std::string cv = clean_var(r);
        auto vit2 = local_vars.find(cv);
        if (vit2 != local_vars.end()) return vit2->second;
        auto git = globals_.find(r);
        if (git != globals_.end()) return git->second;
        auto git2 = globals_.find(cv);
        if (git2 != globals_.end()) return git2->second;
        throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                 "[RuntimeError] " + filename_ + ":" + std::to_string(ln) + ":" +
                                 std::to_string(col) + ": Undefined identifier '" + cv + "'");
    };

    auto make_error_value = [](const Value& raw) -> Value {
        if (raw.kind == ValueKind::Struct && raw.struct_val &&
            (raw.struct_val->type_name == "Error" || raw.struct_val->fields.count("message"))) {
            return raw;
        }
        return Value::make_struct("Error", "struct", {"message"},
                                  {{"message", Value::make_string(raw.format())}});
    };

    size_t ip = 0;
    while (ip < instructions.size()) {
        const auto& ins = instructions[ip];
        ++step_count_;
        if (step_count_ > MAX_STEPS) {
            throw VMRuntimeException(OBS_STATUS_STEP_LIMIT_EXCEEDED,
                                     "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                     std::to_string(ins.column) + ": Execution step limit exceeded");
        }

        const std::string& op = ins.op;
        if (op == "LABEL" || op == "NOOP" || op == "PUSH_SCOPE" || op == "POP_SCOPE" || op == "END_FN") {
            ++ip;
            continue;
        }
        if (op == "HALT" || op == "RET_VOID") {
            return Value::make_void();
        }
        if (op == "RET") {
            return get_reg(ins.args[0], ins.line, ins.column);
        }
        if (op == "JUMP") {
            ip = label_map.at(ins.args[0]);
            continue;
        }
        if (op == "BRANCH_FALSE") {
            Value cond = get_reg(ins.args[0], ins.line, ins.column);
            if (!cond.is_truthy()) {
                ip = label_map.at(ins.args[1]);
                continue;
            }
            ++ip;
            continue;
        }
        if (op == "BRANCH_TRUE") {
            Value cond = get_reg(ins.args[0], ins.line, ins.column);
            if (cond.is_truthy()) {
                ip = label_map.at(ins.args[1]);
                continue;
            }
            ++ip;
            continue;
        }
        if (op == "TRY_BEGIN") {
            try_handlers.push_back(ins.args[0]);
            ++ip;
            continue;
        }
        if (op == "TRY_END") {
            if (!try_handlers.empty()) try_handlers.pop_back();
            ++ip;
            continue;
        }
        if (op == "LOAD_ERR") {
            regs[ins.dst] = active_error_;
            ++ip;
            continue;
        }
        if (op == "RAISE") {
            Value err_obj = make_error_value(get_reg(ins.args[0], ins.line, ins.column));
            if (!try_handlers.empty()) {
                std::string target = try_handlers.back();
                try_handlers.pop_back();
                active_error_ = err_obj;
                ip = label_map.at(target);
                continue;
            }
            throw ObstacleRaisedException(err_obj, ins.line, ins.column);
        }
        if (op == "TRY_UNWRAP") {
            Value val = get_reg(ins.args[0], ins.line, ins.column);
            if (val.kind == ValueKind::Struct && val.struct_val) {
                auto vit = val.struct_val->fields.find("variant");
                if (vit != val.struct_val->fields.end()) {
                    std::string var = vit->second.format();
                    if (var == "Ok" || var == "Some") {
                        auto iv = val.struct_val->fields.find("value");
                        regs[ins.dst] = (iv != val.struct_val->fields.end()) ? iv->second : Value::make_void();
                        ++ip;
                        continue;
                    }
                    if (var == "Err" || var == "None") {
                        if (!is_global_scope) {
                            return val;
                        }
                        Value err_obj = make_error_value(val);
                        if (!try_handlers.empty()) {
                            std::string target = try_handlers.back();
                            try_handlers.pop_back();
                            active_error_ = err_obj;
                            ip = label_map.at(target);
                            continue;
                        }
                        throw ObstacleRaisedException(err_obj, ins.line, ins.column);
                    }
                }
            }
            regs[ins.dst] = val;
            ++ip;
            continue;
        }
        if (op == "RANGE") {
            int64_t start = static_cast<int64_t>(get_reg(ins.args[0], ins.line, ins.column).as_number());
            int64_t end = static_cast<int64_t>(get_reg(ins.args[1], ins.line, ins.column).as_number());
            bool inclusive = (ins.args[2] == "true" || ins.args[2] == "True" || ins.args[2] == "1");
            int64_t stop = inclusive ? (end + 1) : end;
            std::vector<Value> items;
            for (int64_t v = start; v < stop; ++v) items.push_back(Value::make_int(v));
            regs[ins.dst] = Value::make_list(std::move(items));
            ++ip;
            continue;
        }
        if (op == "CAST") {
            Value val = get_reg(ins.args[0], ins.line, ins.column);
            const std::string& target = ins.args[1];
            if (target == "Int" || target == "Int8" || target == "Int16" || target == "Int32" || target == "Int64" ||
                target == "UInt8" || target == "UInt16" || target == "UInt32" || target == "UInt64") {
                try {
                    if (val.kind == ValueKind::String) regs[ins.dst] = Value::make_int(std::stoll(val.str_val));
                    else regs[ins.dst] = Value::make_int(static_cast<int64_t>(val.as_number()));
                } catch (...) {
                    throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                             "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                             std::to_string(ins.column) + ": Cannot cast '" + val.format() + "' to " + target);
                }
            } else if (target == "Float" || target == "Float32" || target == "Float64") {
                try {
                    if (val.kind == ValueKind::String) regs[ins.dst] = Value::make_float(std::stod(val.str_val));
                    else regs[ins.dst] = Value::make_float(val.as_number());
                } catch (...) {
                    throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                             "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                             std::to_string(ins.column) + ": Cannot cast '" + val.format() + "' to " + target);
                }
            } else if (target == "Bool") {
                regs[ins.dst] = Value::make_bool(val.is_truthy());
            } else if (target == "String" || target == "Text") {
                regs[ins.dst] = Value::make_string(val.format());
            } else {
                regs[ins.dst] = val;
            }
            ++ip;
            continue;
        }
        if (op == "CONST_INT") {
            regs[ins.dst] = Value::make_int(std::stoll(ins.args[0]));
        } else if (op == "CONST_FLOAT") {
            regs[ins.dst] = Value::make_float(std::stod(ins.args[0]));
        } else if (op == "CONST_BOOL") {
            regs[ins.dst] = Value::make_bool(ins.args[0] == "true" || ins.args[0] == "True");
        } else if (op == "CONST_STR") {
            const std::string& raw_s = ins.args[0];
            if (raw_s.size() >= 2 && raw_s.front() == '"' && raw_s.back() == '"') {
                JParser sp(raw_s);
                regs[ins.dst] = Value::make_string(sp.parse().str);
            } else {
                regs[ins.dst] = Value::make_string(raw_s);
            }
        } else if (op == "COPY") {
            regs[ins.dst] = get_reg(ins.args[0], ins.line, ins.column);
        } else if (op == "PARAM") {
            if (param_index >= call_args.size()) {
                throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                         "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                         std::to_string(ins.column) + ": Missing parameter argument");
            }
            regs[ins.dst] = call_args[param_index++];
        } else if (op == "LOAD_VAR" || op == "LOAD") {
            regs[ins.dst] = get_reg(ins.args[0], ins.line, ins.column);
        } else if (op == "STORE_VAR" || op == "STORE" || op == "LET_BIND" || op == "MUT_ALLOC") {
            Value val = get_reg(ins.args[0], ins.line, ins.column);
            std::string cv = clean_var(ins.dst);
            local_vars[ins.dst] = val;
            local_vars[cv] = val;
            if (is_global_scope) {
                globals_[cv] = val;
            }
        } else if (op == "UNARY_OP") {
            const std::string& uop = ins.args[0];
            Value v = get_reg(ins.args[1], ins.line, ins.column);
            if (uop == "not") {
                regs[ins.dst] = Value::make_bool(!v.is_truthy());
            } else if (uop == "-") {
                if (v.kind == ValueKind::Float) regs[ins.dst] = Value::make_float(-v.float_val);
                else if (v.kind == ValueKind::Tensor && v.tensor_val) {
                    std::vector<double> out;
                    for (double d : v.tensor_val->flat) out.push_back(-d);
                    regs[ins.dst] = Value::make_tensor_1d(std::move(out));
                } else {
                    regs[ins.dst] = Value::make_int(-v.int_val);
                }
            } else if (uop == "~") {
                regs[ins.dst] = Value::make_int(~v.int_val);
            } else {
                regs[ins.dst] = v;
            }
        } else if (op == "ADD" || op == "SUB" || op == "MUL" || op == "DIV" || op == "MOD" || op == "POW" || op == "MATMUL") {
            Value l = get_reg(ins.args[0], ins.line, ins.column);
            Value r = get_reg(ins.args[1], ins.line, ins.column);

            if (l.kind == ValueKind::Tensor || r.kind == ValueKind::Tensor) {
                if (op == "MATMUL") {
                    if (l.kind != ValueKind::Tensor || r.kind != ValueKind::Tensor) {
                        throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                                 "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                                 std::to_string(ins.column) + ": Matrix product '@' requires two Tensors");
                    }
                    const auto& tl = *l.tensor_val;
                    const auto& tr = *r.tensor_val;
                    if (tl.shape.size() == 1 && tr.shape.size() == 1 && tl.shape[0] == tr.shape[0]) {
                        double dot = 0.0;
                        for (size_t i = 0; i < tl.flat.size(); ++i) dot += tl.flat[i] * tr.flat[i];
                        regs[ins.dst] = Value::make_float(dot);
                    } else if (tl.shape.size() == 2 && tr.shape.size() == 2 && tl.shape[1] == tr.shape[0]) {
                        int64_t m = tl.shape[0], k = tl.shape[1], n = tr.shape[1];
                        std::vector<double> out(static_cast<size_t>(m * n), 0.0);
                        for (int64_t i = 0; i < m; ++i) {
                            for (int64_t j = 0; j < n; ++j) {
                                double sum = 0.0;
                                for (int64_t p = 0; p < k; ++p) {
                                    sum += tl.flat[static_cast<size_t>(i * k + p)] *
                                           tr.flat[static_cast<size_t>(p * n + j)];
                                }
                                out[static_cast<size_t>(i * n + j)] = sum;
                            }
                        }
                        regs[ins.dst] = Value::make_tensor_2d(m, n, std::move(out));
                    } else {
                        throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                                 "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                                 std::to_string(ins.column) + ": Incompatible tensor shapes for '@'");
                    }
                } else {
                    const TensorData* base = (l.kind == ValueKind::Tensor) ? l.tensor_val.get() : r.tensor_val.get();
                    std::vector<double> out(base->flat.size(), 0.0);
                    for (size_t i = 0; i < base->flat.size(); ++i) {
                        double a = (l.kind == ValueKind::Tensor) ? l.tensor_val->flat[i] : l.as_number();
                        double b = (r.kind == ValueKind::Tensor) ? r.tensor_val->flat[i] : r.as_number();
                        if (op == "ADD") out[i] = a + b;
                        else if (op == "SUB") out[i] = a - b;
                        else if (op == "MUL") out[i] = a * b;
                        else if (op == "DIV") {
                            if (b == 0.0) {
                                throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                                         "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                                         std::to_string(ins.column) + ": Division by zero");
                            }
                            out[i] = a / b;
                        }
                    }
                    Value tv;
                    tv.kind = ValueKind::Tensor;
                    tv.tensor_val = std::make_shared<TensorData>();
                    tv.tensor_val->shape = base->shape;
                    tv.tensor_val->flat = std::move(out);
                    regs[ins.dst] = tv;
                }
            } else if (op == "ADD" && (l.kind == ValueKind::String || r.kind == ValueKind::String)) {
                regs[ins.dst] = Value::make_string(l.format() + r.format());
            } else if (l.kind == ValueKind::Float || r.kind == ValueKind::Float) {
                double a = l.as_number();
                double b = r.as_number();
                if (op == "ADD") regs[ins.dst] = Value::make_float(a + b);
                else if (op == "SUB") regs[ins.dst] = Value::make_float(a - b);
                else if (op == "MUL") regs[ins.dst] = Value::make_float(a * b);
                else if (op == "POW") regs[ins.dst] = Value::make_float(std::pow(a, b));
                else if (op == "DIV") {
                    if (b == 0.0) {
                        throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                                 "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                                 std::to_string(ins.column) + ": Division by zero");
                    }
                    regs[ins.dst] = Value::make_float(a / b);
                } else if (op == "MOD") {
                    if (b == 0.0) {
                        throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                                 "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                                 std::to_string(ins.column) + ": Modulo by zero");
                    }
                    regs[ins.dst] = Value::make_float(std::fmod(a, b));
                }
            } else {
                int64_t a = l.int_val;
                int64_t b = r.int_val;
                if (op == "ADD") regs[ins.dst] = Value::make_int(a + b);
                else if (op == "SUB") regs[ins.dst] = Value::make_int(a - b);
                else if (op == "MUL") regs[ins.dst] = Value::make_int(a * b);
                else if (op == "POW") {
                    if (b >= 0) {
                        int64_t p = 1;
                        for (int64_t i = 0; i < b; ++i) p *= a;
                        regs[ins.dst] = Value::make_int(p);
                    } else {
                        regs[ins.dst] = Value::make_float(std::pow(static_cast<double>(a), static_cast<double>(b)));
                    }
                }
                else if (op == "DIV") {
                    if (b == 0) {
                        throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                                 "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                                 std::to_string(ins.column) + ": Division by zero");
                    }
                    if (a % b == 0) {
                        regs[ins.dst] = Value::make_int(a / b);
                    } else {
                        regs[ins.dst] = Value::make_float(static_cast<double>(a) / static_cast<double>(b));
                    }
                } else if (op == "MOD") {
                    if (b == 0) {
                        throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                                 "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                                 std::to_string(ins.column) + ": Modulo by zero");
                    }
                    regs[ins.dst] = Value::make_int(a % b);
                }
            }
        } else if (op == "CMP_EQ" || op == "CMP_NEQ" || op == "CMP_LT" || op == "CMP_LTE" || op == "CMP_GT" || op == "CMP_GTE") {
            Value l = get_reg(ins.args[0], ins.line, ins.column);
            Value r = get_reg(ins.args[1], ins.line, ins.column);
            bool res = false;
            if (l.kind == ValueKind::String && r.kind == ValueKind::String) {
                if (op == "CMP_EQ") res = (l.str_val == r.str_val);
                else if (op == "CMP_NEQ") res = (l.str_val != r.str_val);
                else if (op == "CMP_LT") res = (l.str_val < r.str_val);
                else if (op == "CMP_LTE") res = (l.str_val <= r.str_val);
                else if (op == "CMP_GT") res = (l.str_val > r.str_val);
                else if (op == "CMP_GTE") res = (l.str_val >= r.str_val);
            } else if (l.kind == ValueKind::Bool && r.kind == ValueKind::Bool) {
                if (op == "CMP_EQ") res = (l.bool_val == r.bool_val);
                else if (op == "CMP_NEQ") res = (l.bool_val != r.bool_val);
            } else {
                double a = l.as_number();
                double b = r.as_number();
                if (op == "CMP_EQ") res = (std::fabs(a - b) < 1e-12);
                else if (op == "CMP_NEQ") res = (std::fabs(a - b) >= 1e-12);
                else if (op == "CMP_LT") res = (a < b);
                else if (op == "CMP_LTE") res = (a <= b);
                else if (op == "CMP_GT") res = (a > b);
                else if (op == "CMP_GTE") res = (a >= b);
            }
            regs[ins.dst] = Value::make_bool(res);
        } else if (op == "AND") {
            Value l = get_reg(ins.args[0], ins.line, ins.column);
            Value r = get_reg(ins.args[1], ins.line, ins.column);
            regs[ins.dst] = Value::make_bool(l.is_truthy() && r.is_truthy());
        } else if (op == "OR") {
            Value l = get_reg(ins.args[0], ins.line, ins.column);
            Value r = get_reg(ins.args[1], ins.line, ins.column);
            regs[ins.dst] = Value::make_bool(l.is_truthy() || r.is_truthy());
        } else if (op == "NEG") {
            Value v = get_reg(ins.args[0], ins.line, ins.column);
            if (v.kind == ValueKind::Float) regs[ins.dst] = Value::make_float(-v.float_val);
            else regs[ins.dst] = Value::make_int(-v.int_val);
        } else if (op == "NOT") {
            Value v = get_reg(ins.args[0], ins.line, ins.column);
            regs[ins.dst] = Value::make_bool(!v.is_truthy());
        } else if (op == "MAKE_LIST" || op == "LIST_NEW") {
            std::vector<Value> items;
            items.reserve(ins.args.size());
            for (const auto& a : ins.args) {
                items.push_back(get_reg(a, ins.line, ins.column));
            }
            regs[ins.dst] = Value::make_list(std::move(items));
        } else if (op == "TENSOR_NEW") {
            Value raw = get_reg(ins.args[0], ins.line, ins.column);
            std::vector<double> flat;
            if (raw.kind == ValueKind::List && raw.list_val) {
                for (const auto& item : *raw.list_val) flat.push_back(item.as_number());
            }
            regs[ins.dst] = Value::make_tensor_1d(std::move(flat));
        } else if (op == "ITER_LEN") {
            Value seq = get_reg(ins.args[0], ins.line, ins.column);
            if (seq.kind == ValueKind::List && seq.list_val) {
                regs[ins.dst] = Value::make_int(static_cast<int64_t>(seq.list_val->size()));
            } else if (seq.kind == ValueKind::String) {
                regs[ins.dst] = Value::make_int(static_cast<int64_t>(seq.str_val.size()));
            } else if (seq.kind == ValueKind::Map && seq.map_val) {
                regs[ins.dst] = Value::make_int(static_cast<int64_t>(seq.map_val->size()));
            } else if (seq.kind == ValueKind::Tensor && seq.tensor_val) {
                regs[ins.dst] = Value::make_int(static_cast<int64_t>(seq.tensor_val->flat.size()));
            } else {
                regs[ins.dst] = Value::make_int(0);
            }
        } else if (op == "INDEX_GET") {
            Value target = get_reg(ins.args[0], ins.line, ins.column);
            Value idx_v = get_reg(ins.args[1], ins.line, ins.column);
            int64_t idx = idx_v.int_val;
            if (target.kind == ValueKind::List && target.list_val) {
                if (idx < 0 || static_cast<size_t>(idx) >= target.list_val->size()) {
                    throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                             "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                             std::to_string(ins.column) + ": Index " + std::to_string(idx) +
                                             " out of bounds for length " + std::to_string(target.list_val->size()));
                }
                regs[ins.dst] = (*target.list_val)[static_cast<size_t>(idx)];
            } else if (target.kind == ValueKind::String) {
                if (idx < 0 || static_cast<size_t>(idx) >= target.str_val.size()) {
                    throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                             "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                             std::to_string(ins.column) + ": String index out of range");
                }
                regs[ins.dst] = Value::make_string(std::string(1, target.str_val[static_cast<size_t>(idx)]));
            } else if (target.kind == ValueKind::Map && target.map_val) {
                std::string k = idx_v.format();
                auto it = target.map_val->find(k);
                if (it == target.map_val->end()) {
                    throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                             "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                             std::to_string(ins.column) + ": Key '" + k + "' not found in Map");
                }
                regs[ins.dst] = it->second;
            } else if (target.kind == ValueKind::Tensor && target.tensor_val) {
                if (idx < 0 || static_cast<size_t>(idx) >= target.tensor_val->flat.size()) {
                    throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                             "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                             std::to_string(ins.column) + ": Tensor index out of range");
                }
                regs[ins.dst] = Value::make_float(target.tensor_val->flat[static_cast<size_t>(idx)]);
            } else {
                throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                         "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                         std::to_string(ins.column) + ": Cannot index non-list value");
            }
        } else if (op == "INDEX_SET") {
            Value target = get_reg(ins.dst, ins.line, ins.column);
            Value idx_v = get_reg(ins.args[0], ins.line, ins.column);
            Value val = get_reg(ins.args[1], ins.line, ins.column);
            int64_t idx = idx_v.int_val;
            if (target.kind == ValueKind::List && target.list_val) {
                if (idx < 0 || static_cast<size_t>(idx) >= target.list_val->size()) {
                    throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                             "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                             std::to_string(ins.column) + ": List index out of range");
                }
                (*target.list_val)[static_cast<size_t>(idx)] = val;
            } else if (target.kind == ValueKind::Map && target.map_val) {
                (*target.map_val)[idx_v.format()] = val;
            }
        } else if (op == "MEMBER_GET" || op == "GET_FIELD") {
            Value obj = get_reg(ins.args[0], ins.line, ins.column);
            const std::string& field = ins.args[1];
            if (obj.kind == ValueKind::Struct && obj.struct_val) {
                auto it = obj.struct_val->fields.find(field);
                if (it != obj.struct_val->fields.end()) {
                    regs[ins.dst] = it->second;
                } else {
                    throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                             "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                             std::to_string(ins.column) + ": Unknown field '" + field + "'");
                }
            } else if (obj.kind == ValueKind::Tensor && obj.tensor_val) {
                if (field == "shape") {
                    std::vector<Value> sh;
                    for (int64_t d : obj.tensor_val->shape) sh.push_back(Value::make_int(d));
                    regs[ins.dst] = Value::make_list(std::move(sh));
                } else if (field == "size") {
                    regs[ins.dst] = Value::make_int(static_cast<int64_t>(obj.tensor_val->flat.size()));
                } else if (field == "ndim") {
                    regs[ins.dst] = Value::make_int(static_cast<int64_t>(obj.tensor_val->shape.size()));
                }
            } else {
                throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                         "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                         std::to_string(ins.column) + ": Member access on non-struct");
            }
        } else if (op == "MEMBER_SET" || op == "SET_FIELD") {
            Value obj = get_reg(ins.dst, ins.line, ins.column);
            const std::string& field = ins.args[0];
            Value val = get_reg(ins.args[1], ins.line, ins.column);
            if (obj.kind == ValueKind::Struct && obj.struct_val) {
                obj.struct_val->fields[field] = val;
            }
        } else if (op == "DECL_STRUCT" || op == "DECL_MODEL" || op == "DEF_TYPE") {
            std::vector<std::string> fields;
            for (const auto& fspec : ins.args) {
                size_t colon = fspec.find(':');
                fields.push_back(colon != std::string::npos ? fspec.substr(0, colon) : fspec);
            }
            struct_layouts_[ins.dst] = std::move(fields);
            struct_kinds_[ins.dst] = (op == "DECL_MODEL") ? "model" : "struct";
        } else if (op == "DECL_ENGINE") {
            has_engine_activity_ = true;
            std::string decl_kind = ins.args[0];
            std::string type_name = "Struct";
            if (decl_kind == "world") type_name = "World";
            else if (decl_kind == "agent") type_name = "Agent";
            else if (decl_kind == "network") type_name = "Network";
            else if (decl_kind == "entity") type_name = "Entity";
            else if (decl_kind == "scene") type_name = "Scene";
            else if (decl_kind == "system") type_name = "System";
            else if (decl_kind == "npc") type_name = "NPC";

            std::vector<std::string> order = {"name"};
            std::map<std::string, Value> fields;
            fields["name"] = Value::make_string(ins.dst);

            for (size_t i = 1; i < ins.args.size(); ++i) {
                const std::string& kv = ins.args[i];
                size_t eq = kv.find('=');
                if (eq != std::string::npos) {
                    std::string k = kv.substr(0, eq);
                    std::string r = kv.substr(eq + 1);
                    order.push_back(k);
                    fields[k] = get_reg(r, ins.line, ins.column);
                }
            }

            if (decl_kind == "world") {
                if (fields.find("physics") == fields.end()) fields["physics"] = Value::make_string("enabled");
                if (fields.find("terrain") == fields.end()) fields["terrain"] = Value::make_string("procedural");
                if (fields.find("weather") == fields.end()) fields["weather"] = Value::make_string("dynamic");
                if (fields.find("ai_controller") == fields.end()) fields["ai_controller"] = Value::make_string("none");
                fields["tick_count"] = Value::make_int(0);
                fields["entity_count"] = Value::make_int(static_cast<int64_t>(ecs_entities_.size()));
                order.push_back("tick_count");
                order.push_back("entity_count");
                audit_log_.push_back({sim_ticks_, "world:" + ins.dst, "declare_world", true,
                                      "Initialized world " + ins.dst});
            } else if (decl_kind == "agent") {
                std::string ctrl = fields.count("control")
                                       ? fields["control"].format()
                                       : (fields.count("autonomy") ? fields["autonomy"].format() : "permitted_entities");
                if (ctrl == "unrestricted_os" || ctrl == "root_shell" || ctrl == "host_filesystem" || ctrl == "kernel_access") {
                    audit_log_.push_back({sim_ticks_, "agent:" + ins.dst, "request_control:" + ctrl, false,
                                          "Blocked unsafe control scope " + ctrl});
                    throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                             "[RuntimeError] " + filename_ + ":" + std::to_string(ins.line) + ":" +
                                             std::to_string(ins.column) + ": Agent '" + ins.dst + "' requested forbidden control mode '" + ctrl + "'");
                }
                if (fields.find("goal") == fields.end()) fields["goal"] = Value::make_string("general_assistance");
                fields["memory_count"] = Value::make_int(0);
                fields["autonomy_mode"] = Value::make_string("bounded_sandbox");
                order.push_back("memory_count");
                order.push_back("autonomy_mode");
                audit_log_.push_back({sim_ticks_, "agent:" + ins.dst, "declare_agent(control=" + ctrl + ")", true,
                                      "Verified safe agent sandbox boundary"});
            } else if (decl_kind == "network") {
                if (fields.find("architecture") == fields.end()) fields["architecture"] = Value::make_string("MLP");
                audit_log_.push_back({sim_ticks_, "network:" + ins.dst, "declare_network", true,
                                      "Initialized neural network " + ins.dst});
            } else if (decl_kind == "entity") {
                ECSEntity ent;
                ent.id = next_entity_id_++;
                ent.name = ins.dst;
                ent.tag = "Entity";
                ent.components = {"Transform", "Health"};
                if (fields.count("component.Transform.position") &&
                    fields["component.Transform.position"].kind == ValueKind::Struct) {
                    auto& pos_st = fields["component.Transform.position"].struct_val->fields;
                    ent.x = pos_st["x"].as_number();
                    ent.y = pos_st["y"].as_number();
                    ent.z = pos_st["z"].as_number();
                }
                ecs_entities_.push_back(ent);
                fields["id"] = Value::make_int(ent.id);
                fields["tag"] = Value::make_string("Entity");
                order.push_back("id");
                order.push_back("tag");
                audit_log_.push_back({sim_ticks_, "entity:" + ins.dst, "declare_entity", true,
                                      "Registered ECS entity " + ins.dst});
            } else if (decl_kind == "scene") {
                SceneGraph sg;
                sg.name = ins.dst;
                sg.nodes.push_back({"MainCamera", "PerspectiveCamera", 0.0, 5.0, -10.0});
                scenes_[ins.dst] = sg;
                fields["node_count"] = Value::make_int(1);
                order.push_back("node_count");
            } else if (decl_kind == "npc") {
                if (fields.find("behavior") == fields.end()) fields["behavior"] = Value::make_string("autonomous");
                fields["state"] = Value::make_string("idle");
                fields["last_action"] = Value::make_string("observe");
                order.push_back("state");
                order.push_back("last_action");
                audit_log_.push_back({sim_ticks_, "npc:" + ins.dst, "register_npc_cognition", true,
                                      "Registered autonomous NPC " + ins.dst});
            }

            Value inst = Value::make_struct(type_name, decl_kind, std::move(order), std::move(fields));
            local_vars[ins.dst] = inst;
            if (is_global_scope) globals_[ins.dst] = inst;
        } else if (op == "CALL") {
            const std::string& fn_name = ins.args[0];
            if (fn_name == "__decl_engine__" && ins.args.size() >= 3) {
                has_engine_activity_ = true;
                std::string decl_kind = get_reg(ins.args[1], ins.line, ins.column).format();
                std::string obj_name = get_reg(ins.args[2], ins.line, ins.column).format();
                std::string type_name = (decl_kind == "world") ? "World" : (decl_kind == "agent" ? "Agent" : "NPC");
                std::vector<std::string> order = {"name"};
                std::map<std::string, Value> fields;
                fields["name"] = Value::make_string(obj_name);
                for (size_t i = 3; i < ins.args.size(); ++i) {
                    const std::string& kv = ins.args[i];
                    size_t eq = kv.find('=');
                    if (eq != std::string::npos) {
                        std::string k = kv.substr(0, eq);
                        std::string r = kv.substr(eq + 1);
                        order.push_back(k);
                        fields[k] = get_reg(r, ins.line, ins.column);
                    }
                }
                if (decl_kind == "world") {
                    if (fields.find("physics") == fields.end()) fields["physics"] = Value::make_string("enabled");
                    if (fields.find("terrain") == fields.end()) fields["terrain"] = Value::make_string("procedural");
                    if (fields.find("weather") == fields.end()) fields["weather"] = Value::make_string("dynamic");
                    if (fields.find("ai_controller") == fields.end()) fields["ai_controller"] = Value::make_string("none");
                    fields["tick_count"] = Value::make_int(0);
                    fields["entity_count"] = Value::make_int(0);
                    order.push_back("tick_count");
                    order.push_back("entity_count");
                } else if (decl_kind == "agent") {
                    fields["memory_count"] = Value::make_int(0);
                    order.push_back("memory_count");
                } else if (decl_kind == "npc") {
                    fields["state"] = Value::make_string("idle");
                    fields["last_action"] = Value::make_string("observe");
                    order.push_back("state");
                    order.push_back("last_action");
                }
                regs[ins.dst] = Value::make_struct(type_name, decl_kind, std::move(order), std::move(fields));
            } else {
                std::vector<Value> cargs;
                std::map<std::string, Value> named_args;
                for (size_t i = 1; i < ins.args.size(); ++i) {
                    const std::string& raw_a = ins.args[i];
                    size_t eq = raw_a.find('=');
                    if (eq != std::string::npos && raw_a[0] != '%') {
                        named_args[raw_a.substr(0, eq)] = get_reg(raw_a.substr(eq + 1), ins.line, ins.column);
                    } else {
                        cargs.push_back(get_reg(raw_a, ins.line, ins.column));
                    }
                }
                try {
                    regs[ins.dst] = invoke_call(fn_name, cargs, named_args, ins.line, ins.column, call_depth);
                } catch (const ObstacleRaisedException& re) {
                    if (!try_handlers.empty()) {
                        std::string target = try_handlers.back();
                        try_handlers.pop_back();
                        active_error_ = re.error_val;
                        ip = label_map.at(target);
                        continue;
                    }
                    throw;
                } catch (const VMRuntimeException& ve) {
                    if (!try_handlers.empty()) {
                        std::string target = try_handlers.back();
                        try_handlers.pop_back();
                        active_error_ = Value::make_struct("Error", "struct", {"message"},
                                                           {{"message", Value::make_string(ve.what())}});
                        ip = label_map.at(target);
                        continue;
                    }
                    throw;
                }
            }
        }

        ++ip;
    }

    return Value::make_void();
}

Value VirtualMachine::invoke_call(const std::string& fn_name,
                                  const std::vector<Value>& args,
                                  const std::map<std::string, Value>& named_args,
                                  int line, int col,
                                  size_t call_depth) {
    // 1. User-defined OBIR function (with named & default parameter support)
    auto fn_it = functions_.find(fn_name);
    if (fn_it != functions_.end()) {
        std::map<std::string, Value> frame_locals;
        std::vector<Value> resolved_args;
        const auto& fn_def = fn_it->second;
        for (size_t i = 0; i < fn_def.params.size(); ++i) {
            std::string pname = fn_def.params[i];
            size_t colon = pname.find(':');
            if (colon != std::string::npos) pname = pname.substr(0, colon);
            Value bound = Value::make_void();
            if (i < args.size()) {
                bound = args[i];
            } else {
                auto nit = named_args.find(pname);
                if (nit != named_args.end()) {
                    bound = nit->second;
                } else if (i < fn_def.param_defaults.size() && fn_def.param_defaults[i].has_default) {
                    bound = fn_def.param_defaults[i].value;
                } else {
                    throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                             "[RuntimeError] " + filename_ + ":" + std::to_string(line) + ":" +
                                             std::to_string(col) + ": Missing required argument '" + pname + "' in call to '" + fn_name + "'");
                }
            }
            frame_locals[pname] = bound;
            frame_locals["%" + pname] = bound;
            resolved_args.push_back(bound);
        }
        return execute_stream(fn_def.instructions, frame_locals, resolved_args, false, call_depth + 1);
    }

    // 2. Custom struct / data / model constructor (positional & named fields)
    auto st_it = struct_layouts_.find(fn_name);
    if (st_it != struct_layouts_.end()) {
        const auto& field_names = st_it->second;
        std::map<std::string, Value> field_map;
        for (size_t i = 0; i < field_names.size(); ++i) {
            const auto& fname = field_names[i];
            if (i < args.size()) {
                field_map[fname] = args[i];
            } else {
                auto nit = named_args.find(fname);
                if (nit != named_args.end()) {
                    field_map[fname] = nit->second;
                } else {
                    field_map[fname] = Value::make_void();
                }
            }
        }
        return Value::make_struct(fn_name, struct_kinds_[fn_name], field_names, std::move(field_map));
    }

    // 3. Built-in core, v1.0 error/option/bitwise, tensor, 3D math, ECS, scene, simulation, and AGI functions
    if (fn_name == "print" || fn_name == "show") {
        std::ostringstream oss;
        for (size_t i = 0; i < args.size(); ++i) {
            if (i > 0) oss << " ";
            oss << args[i].format();
        }
        stdout_lines_.push_back(oss.str());
        return Value::make_void();
    }
    if (fn_name == "Some" || fn_name == "Ok") {
        Value inner = args.empty() ? Value::make_void() : args[0];
        return Value::make_struct(fn_name == "Some" ? "Option" : "Result", "enum",
                                  {"variant", "value"},
                                  {{"variant", Value::make_string(fn_name)}, {"value", inner}});
    }
    if (fn_name == "None") {
        return Value::make_struct("Option", "enum", {"variant"},
                                  {{"variant", Value::make_string("None")}});
    }
    if (fn_name == "Err") {
        std::string msg = args.empty() ? "error" : args[0].format();
        return Value::make_struct("Error", "enum", {"variant", "message"},
                                  {{"variant", Value::make_string("Err")},
                                   {"message", Value::make_string(msg)}});
    }
    if (fn_name == "__is_err__") {
        if (args.empty()) return Value::make_bool(false);
        if (args[0].kind == ValueKind::Struct && args[0].struct_val) {
            auto it = args[0].struct_val->fields.find("variant");
            if (it != args[0].struct_val->fields.end() && it->second.format() == "Err") {
                return Value::make_bool(true);
            }
            if (args[0].struct_val->type_name == "Error") {
                return Value::make_bool(true);
            }
        }
        return Value::make_bool(false);
    }
    if (fn_name == "__try_unwrap__") {
        if (args.empty()) return Value::make_void();
        if (args[0].kind == ValueKind::Struct && args[0].struct_val) {
            auto it = args[0].struct_val->fields.find("value");
            if (it != args[0].struct_val->fields.end()) {
                return it->second;
            }
        }
        return args[0];
    }
    if (fn_name == "__raise_unhandled__") {
        std::string msg = args.empty() ? "Unhandled error" : args[0].format();
        throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                                 "[RuntimeError] " + filename_ + ":" + std::to_string(line) + ":" +
                                 std::to_string(col) + ": Unhandled raised error: " + msg);
    }
    if (fn_name == "__v1_binop__" && args.size() >= 3) {
        std::string bop = args[0].format();
        const Value& l = args[1];
        const Value& r = args[2];
        if (bop == "??") {
            if (l.kind == ValueKind::Void) return r;
            if (l.kind == ValueKind::Struct && l.struct_val) {
                auto it = l.struct_val->fields.find("variant");
                if (it != l.struct_val->fields.end()) {
                    std::string var = it->second.format();
                    if (var == "None" || var == "Err") return r;
                    auto vit = l.struct_val->fields.find("value");
                    if (vit != l.struct_val->fields.end()) return vit->second;
                }
            }
            return l;
        }
        int64_t a = l.int_val;
        int64_t b = r.int_val;
        if (bop == "&") return Value::make_int(a & b);
        if (bop == "|") return Value::make_int(a | b);
        if (bop == "^") return Value::make_int(a ^ b);
        if (bop == "<<") return Value::make_int(a << b);
        if (bop == ">>") return Value::make_int(a >> b);
        return Value::make_int(0);
    }
    if (fn_name == "research") {
        std::string topic = args.empty() ? "general" : args[0].format();
        return Value::make_string("Completed sandboxed research on: " + topic);
    }
    if (fn_name == "infer") {
        return Value::make_tensor_1d({0.92, 0.05, 0.03});
    }
    if (fn_name == "train") {
        return Value::make_float(0.0412);
    }
    if (fn_name == "range") {
        int64_t start = 0, stop = 0, step = 1;
        if (args.size() == 1) {
            stop = args[0].int_val;
        } else if (args.size() >= 2) {
            start = args[0].int_val;
            stop = args[1].int_val;
            if (args.size() >= 3) step = args[2].int_val;
        }
        std::vector<Value> items;
        if (step > 0) {
            for (int64_t v = start; v < stop; v += step) items.push_back(Value::make_int(v));
        } else if (step < 0) {
            for (int64_t v = start; v > stop; v += step) items.push_back(Value::make_int(v));
        }
        return Value::make_list(std::move(items));
    }
    if (fn_name == "len") {
        if (args.empty()) return Value::make_int(0);
        if (args[0].kind == ValueKind::List && args[0].list_val) {
            return Value::make_int(static_cast<int64_t>(args[0].list_val->size()));
        }
        if (args[0].kind == ValueKind::String) {
            return Value::make_int(static_cast<int64_t>(args[0].str_val.size()));
        }
        if (args[0].kind == ValueKind::Tensor && args[0].tensor_val) {
            return Value::make_int(static_cast<int64_t>(args[0].tensor_val->flat.size()));
        }
        return Value::make_int(0);
    }
    if (fn_name == "str" || fn_name == "to_str") {
        return Value::make_string(args.empty() ? "" : args[0].format());
    }
    if (fn_name == "int") {
        if (args.empty()) return Value::make_int(0);
        if (args[0].kind == ValueKind::String) return Value::make_int(std::stoll(args[0].str_val));
        return Value::make_int(static_cast<int64_t>(args[0].as_number()));
    }
    if (fn_name == "float") {
        if (args.empty()) return Value::make_float(0.0);
        if (args[0].kind == ValueKind::String) return Value::make_float(std::stod(args[0].str_val));
        return Value::make_float(args[0].as_number());
    }
    if (fn_name == "abs") {
        if (args[0].kind == ValueKind::Int) return Value::make_int(std::llabs(args[0].int_val));
        return Value::make_float(std::fabs(args[0].as_number()));
    }
    if (fn_name == "sqrt") return Value::make_float(std::sqrt(args[0].as_number()));
    if (fn_name == "sin") return Value::make_float(std::sin(args[0].as_number()));
    if (fn_name == "cos") return Value::make_float(std::cos(args[0].as_number()));
    if (fn_name == "lerp") {
        double a = args[0].as_number(), b = args[1].as_number(), t = args[2].as_number();
        return Value::make_float(a + (b - a) * t);
    }
    if (fn_name == "clamp") {
        double x = args[0].as_number(), lo = args[1].as_number(), hi = args[2].as_number();
        return Value::make_float(std::max(lo, std::min(hi, x)));
    }
    if (fn_name == "sum" || fn_name == "min" || fn_name == "max") {
        std::vector<double> vals;
        if (args[0].kind == ValueKind::Tensor && args[0].tensor_val) {
            vals = args[0].tensor_val->flat;
        } else if (args[0].kind == ValueKind::List && args[0].list_val) {
            for (const auto& v : *args[0].list_val) vals.push_back(v.as_number());
        }
        if (vals.empty()) return Value::make_float(0.0);
        if (fn_name == "sum") {
            double s = 0.0;
            for (double d : vals) s += d;
            return Value::make_float(s);
        }
        if (fn_name == "min") return Value::make_float(*std::min_element(vals.begin(), vals.end()));
        return Value::make_float(*std::max_element(vals.begin(), vals.end()));
    }
    if (fn_name == "tensor") {
        if (args.empty() || args[0].kind != ValueKind::List || !args[0].list_val) {
            return Value::make_tensor_1d({});
        }
        const auto& outer = *args[0].list_val;
        if (!outer.empty() && outer[0].kind == ValueKind::List && outer[0].list_val) {
            int64_t rows = static_cast<int64_t>(outer.size());
            int64_t cols = static_cast<int64_t>(outer[0].list_val->size());
            std::vector<double> flat;
            for (const auto& r : outer) {
                if (r.kind == ValueKind::List && r.list_val) {
                    for (const auto& c : *r.list_val) flat.push_back(c.as_number());
                }
            }
            return Value::make_tensor_2d(rows, cols, std::move(flat));
        }
        std::vector<double> flat;
        for (const auto& x : outer) flat.push_back(x.as_number());
        return Value::make_tensor_1d(std::move(flat));
    }
    if (fn_name == "zeros" || fn_name == "ones") {
        double fill = (fn_name == "ones") ? 1.0 : 0.0;
        if (args.size() == 1) {
            int64_t n = args[0].int_val;
            return Value::make_tensor_1d(std::vector<double>(static_cast<size_t>(n), fill));
        }
        int64_t r = args[0].int_val;
        int64_t c = args[1].int_val;
        return Value::make_tensor_2d(r, c, std::vector<double>(static_cast<size_t>(r * c), fill));
    }

    // 3D Math Builtins
    if (fn_name == "vec2") {
        return Value::make_struct("Vec2", "struct", {"x", "y"},
                                  {{"x", Value::make_float(args[0].as_number())},
                                   {"y", Value::make_float(args[1].as_number())}});
    }
    if (fn_name == "vec3") {
        return Value::make_struct("Vec3", "struct", {"x", "y", "z"},
                                  {{"x", Value::make_float(args[0].as_number())},
                                   {"y", Value::make_float(args[1].as_number())},
                                   {"z", Value::make_float(args[2].as_number())}});
    }
    if (fn_name == "vec3_distance") {
        double ax = args[0].struct_val->fields["x"].as_number();
        double ay = args[0].struct_val->fields["y"].as_number();
        double az = args[0].struct_val->fields["z"].as_number();
        double bx = args[1].struct_val->fields["x"].as_number();
        double by = args[1].struct_val->fields["y"].as_number();
        double bz = args[1].struct_val->fields["z"].as_number();
        double dx = ax - bx, dy = ay - by, dz = az - bz;
        return Value::make_float(std::round(std::sqrt(dx * dx + dy * dy + dz * dz) * 1e6) / 1e6);
    }

    // Generation 1 ECS, Simulation, Scene & AGI Builtins
    if (fn_name == "world_bind_agent") {
        has_engine_activity_ = true;
        if (args.size() >= 2 && args[0].kind == ValueKind::Struct && args[1].kind == ValueKind::Struct) {
            std::string agent_name = args[1].struct_val->fields["name"].format();
            args[0].struct_val->fields["ai_controller"] = Value::make_string(agent_name);
            audit_log_.push_back({sim_ticks_, "agent:" + agent_name,
                                  "bind_to_world(" + args[0].struct_val->fields["name"].format() + ")",
                                  true, "Bound agent controller to world simulation"});
        }
        return Value::make_bool(true);
    }
    if (fn_name == "world_register_npc" || fn_name == "ecs_spawn") {
        has_engine_activity_ = true;
        ECSEntity ent;
        ent.id = next_entity_id_++;
        if (fn_name == "world_register_npc" && args[1].kind == ValueKind::Struct) {
            ent.name = args[1].struct_val->fields["name"].format();
            ent.tag = "NPC";
            ent.components = {"Transform3D", "AutonomousNPC", "EpisodicMemory"};
        } else {
            ent.name = args[1].format();
            ent.tag = "Actor";
            ent.components = {"Transform3D"};
        }
        ent.x = args.size() > 2 ? args[2].as_number() : 0.0;
        ent.y = args.size() > 3 ? args[3].as_number() : 0.0;
        ent.z = args.size() > 4 ? args[4].as_number() : 0.0;
        ecs_entities_.push_back(ent);
        if (args[0].kind == ValueKind::Struct) {
            args[0].struct_val->fields["entity_count"] =
                Value::make_int(static_cast<int64_t>(ecs_entities_.size()));
        }
        return Value::make_struct("Entity", "struct", {"id", "name", "tag"},
                                  {{"id", Value::make_int(ent.id)},
                                   {"name", Value::make_string(ent.name)},
                                   {"tag", Value::make_string(ent.tag)}});
    }
    if (fn_name == "ecs_set_velocity") {
        has_engine_activity_ = true;
        int64_t eid = (args[1].kind == ValueKind::Struct) ? args[1].struct_val->fields["id"].int_val : args[1].int_val;
        for (auto& e : ecs_entities_) {
            if (e.id == eid) {
                e.vx = args[2].as_number();
                e.vy = args[3].as_number();
                e.vz = args[4].as_number();
            }
        }
        return Value::make_bool(true);
    }
    if (fn_name == "spawn_dynamic_actor") {
        has_engine_activity_ = true;
        ECSEntity ent;
        ent.id = next_entity_id_++;
        ent.name = args[1].format();
        ent.tag = "DynamicBody";
        ent.x = args[2].as_number();
        ent.y = args[3].as_number();
        ent.z = args[4].as_number();
        ent.vx = args[5].as_number();
        ent.vy = args[6].as_number();
        ent.vz = args[7].as_number();
        ent.components = {"Transform3D", "RigidBody"};
        ecs_entities_.push_back(ent);
        if (args[0].kind == ValueKind::Struct) {
            args[0].struct_val->fields["entity_count"] =
                Value::make_int(static_cast<int64_t>(ecs_entities_.size()));
        }
        return Value::make_struct("Entity", "struct", {"id", "name", "tag"},
                                  {{"id", Value::make_int(ent.id)},
                                   {"name", Value::make_string(ent.name)},
                                   {"tag", Value::make_string(ent.tag)}});
    }
    if (fn_name == "step_deterministic_60hz" || fn_name == "sim_run_frames") {
        has_engine_activity_ = true;
        int64_t frames = args[1].int_val;
        double dt = (args.size() >= 3) ? args[2].as_number() : 0.016667;
        for (int64_t f = 0; f < frames; ++f) {
            ++sim_ticks_;
            sim_time_sec_ += dt;
            for (auto& e : ecs_entities_) {
                e.x = std::round((e.x + e.vx * dt) * 1e6) / 1e6;
                e.y = std::round((e.y + e.vy * dt) * 1e6) / 1e6;
                e.z = std::round((e.z + e.vz * dt) * 1e6) / 1e6;
            }
        }
        if (args[0].kind == ValueKind::Struct) {
            args[0].struct_val->fields["tick_count"] = Value::make_int(sim_ticks_);
        }
        uint32_t cs = update_checksum();
        return Value::make_int(static_cast<int64_t>(cs));
    }
    if (fn_name == "ecs_get_position") {
        int64_t eid = (args[1].kind == ValueKind::Struct) ? args[1].struct_val->fields["id"].int_val : args[1].int_val;
        for (const auto& e : ecs_entities_) {
            if (e.id == eid) {
                return Value::make_struct("Vec3", "struct", {"x", "y", "z"},
                                          {{"x", Value::make_float(e.x)},
                                           {"y", Value::make_float(e.y)},
                                           {"z", Value::make_float(e.z)}});
            }
        }
        return Value::make_struct("Vec3", "struct", {"x", "y", "z"},
                                  {{"x", Value::make_float(0.0)},
                                   {"y", Value::make_float(0.0)},
                                   {"z", Value::make_float(0.0)}});
    }
    if (fn_name == "plan_and_score" || fn_name == "reason_evaluate_plan") {
        return Value::make_float(0.97);
    }
    if (fn_name == "memory_store") {
        has_engine_activity_ = true;
        std::string ag_name = (args[0].kind == ValueKind::Struct) ? args[0].struct_val->fields["name"].format() : args[0].format();
        auto& vec = agent_memories_[ag_name];
        vec.push_back({static_cast<int64_t>(vec.size() + 1), args[1].format(), args[2].format(), args[3].format()});
        if (args[0].kind == ValueKind::Struct) {
            args[0].struct_val->fields["memory_count"] = Value::make_int(static_cast<int64_t>(vec.size()));
        }
        return Value::make_int(static_cast<int64_t>(vec.size()));
    }
    if (fn_name == "memory_search") {
        std::string ag_name = (args[0].kind == ValueKind::Struct) ? args[0].struct_val->fields["name"].format() : args[0].format();
        std::vector<Value> results;
        for (const auto& m : agent_memories_[ag_name]) {
            results.push_back(Value::make_string(m.key + " (" + m.kind + ", sim=0.91): " + m.content));
        }
        return Value::make_list(std::move(results));
    }
    if (fn_name == "agent_execute_tool") {
        has_engine_activity_ = true;
        std::string ag_name = (args[0].kind == ValueKind::Struct) ? args[0].struct_val->fields["name"].format() : args[0].format();
        std::string tool = args[1].format();
        std::string arg = args.size() > 2 ? args[2].format() : "";
        bool blocked = (tool == "os_shell" || tool == "exec_process" || tool == "delete_host_file" ||
                        tool == "raw_socket" || tool == "modify_permissions");
        audit_log_.push_back({sim_ticks_, "agent:" + ag_name, "tool:" + tool + "(" + arg + ")", !blocked,
                              blocked ? "Denied restricted host OS tool" : "Approved sandboxed engine tool"});
        if (blocked) {
            return Value::make_string("[DENIED:SANDBOX_POLICY] Agent '" + ag_name + "' blocked from invoking '" + tool + "'");
        }
        return Value::make_string("[APPROVED] " + ag_name + " executed " + tool + "(" + arg + ")");
    }
    if (fn_name == "npc_perceive_and_act") {
        has_engine_activity_ = true;
        std::string npc_name = (args[0].kind == ValueKind::Struct) ? args[0].struct_val->fields["name"].format() : args[0].format();
        std::string world_name = (args[1].kind == ValueKind::Struct) ? args[1].struct_val->fields["name"].format() : args[1].format();
        std::string stimulus = args[2].format();
        std::string act = npc_name + " perceived '" + stimulus + "' in " + world_name +
                          " (weather=dynamic) -> patrolling perimeter & logging episodic memory";
        if (args[0].kind == ValueKind::Struct) {
            args[0].struct_val->fields["state"] = Value::make_string("active");
            args[0].struct_val->fields["last_action"] = Value::make_string(act);
        }
        return Value::make_string(act);
    }
    if (fn_name == "create_default_stage") {
        has_engine_activity_ = true;
        std::string sname = args[0].format();
        SceneGraph sg;
        sg.name = sname;
        sg.nodes.push_back({"MainCamera", "PerspectiveCamera", 0.0, 5.0, -10.0});
        sg.nodes.push_back({"SunLight", "DirectionalLight", 10.0, 20.0, -5.0});
        scenes_[sname] = sg;
        return Value::make_struct("Scene", "struct", {"name", "node_count", "gltf_version"},
                                  {{"name", Value::make_string(sname)},
                                   {"node_count", Value::make_int(2)},
                                   {"gltf_version", Value::make_string("2.0")}});
    }
    if (fn_name == "scene_add_node") {
        has_engine_activity_ = true;
        std::string sname = (args[0].kind == ValueKind::Struct) ? args[0].struct_val->fields["name"].format() : args[0].format();
        auto& sg = scenes_[sname];
        sg.nodes.push_back({args[1].format(), args[2].format(),
                            args[3].as_number(), args[4].as_number(), args[5].as_number()});
        int64_t cnt = static_cast<int64_t>(sg.nodes.size());
        if (args[0].kind == ValueKind::Struct) {
            args[0].struct_val->fields["node_count"] = Value::make_int(cnt);
        }
        return Value::make_int(cnt);
    }
    if (fn_name == "scene_node_count") {
        std::string sname = (args[0].kind == ValueKind::Struct) ? args[0].struct_val->fields["name"].format() : args[0].format();
        return Value::make_int(static_cast<int64_t>(scenes_[sname].nodes.size()));
    }

    // Generation 2 Result / Option helpers
    if (fn_name == "is_ok" || fn_name == "is_err" || fn_name == "is_some" || fn_name == "is_none") {
        std::string target_var = (fn_name == "is_ok") ? "Ok" : (fn_name == "is_err" ? "Err" : (fn_name == "is_some" ? "Some" : "None"));
        if (!args.empty() && args[0].kind == ValueKind::Struct && args[0].struct_val) {
            auto vit = args[0].struct_val->fields.find("variant");
            if (vit != args[0].struct_val->fields.end() && vit->second.format() == target_var) {
                return Value::make_bool(true);
            }
        }
        return Value::make_bool(false);
    }
    if (fn_name == "unwrap" || fn_name == "unwrap_or") {
        if (!args.empty() && args[0].kind == ValueKind::Struct && args[0].struct_val) {
            auto vit = args[0].struct_val->fields.find("variant");
            if (vit != args[0].struct_val->fields.end()) {
                std::string var = vit->second.format();
                if (var == "Ok" || var == "Some") {
                    auto iv = args[0].struct_val->fields.find("value");
                    return (iv != args[0].struct_val->fields.end()) ? iv->second : Value::make_void();
                }
                if (fn_name == "unwrap_or" && args.size() >= 2) return args[1];
                throw ObstacleRaisedException(args[0], line, col);
            }
        }
        return args.empty() ? Value::make_void() : args[0];
    }

    // Generation 2 Text stdlib builtins
    if (fn_name == "text_upper" && !args.empty()) {
        std::string s = args[0].format();
        std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return static_cast<char>(std::toupper(c)); });
        return Value::make_string(std::move(s));
    }
    if (fn_name == "text_lower" && !args.empty()) {
        std::string s = args[0].format();
        std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
        return Value::make_string(std::move(s));
    }
    if (fn_name == "text_trim" && !args.empty()) {
        std::string s = args[0].format();
        size_t a = 0;
        while (a < s.size() && std::isspace(static_cast<unsigned char>(s[a]))) ++a;
        size_t b = s.size();
        while (b > a && std::isspace(static_cast<unsigned char>(s[b - 1]))) --b;
        return Value::make_string(s.substr(a, b - a));
    }
    if (fn_name == "text_split" && args.size() >= 2) {
        std::string s = args[0].format();
        std::string sep = args[1].format();
        std::vector<Value> parts;
        if (sep.empty()) {
            for (char c : s) parts.push_back(Value::make_string(std::string(1, c)));
        } else {
            size_t start = 0;
            while (true) {
                size_t pos = s.find(sep, start);
                if (pos == std::string::npos) {
                    parts.push_back(Value::make_string(s.substr(start)));
                    break;
                }
                parts.push_back(Value::make_string(s.substr(start, pos - start)));
                start = pos + sep.size();
            }
        }
        return Value::make_list(std::move(parts));
    }
    if ((fn_name == "text_join" || fn_name == "list_join") && args.size() >= 2) {
        std::string sep = (fn_name == "text_join") ? args[0].format() : args[1].format();
        const Value& lst = (fn_name == "text_join") ? args[1] : args[0];
        std::ostringstream oss;
        if (lst.kind == ValueKind::List && lst.list_val) {
            for (size_t i = 0; i < lst.list_val->size(); ++i) {
                if (i > 0) oss << sep;
                oss << (*lst.list_val)[i].format();
            }
        }
        return Value::make_string(oss.str());
    }
    if (fn_name == "text_contains" && args.size() >= 2) {
        return Value::make_bool(args[0].format().find(args[1].format()) != std::string::npos);
    }
    if (fn_name == "text_starts_with" && args.size() >= 2) {
        std::string s = args[0].format(), p = args[1].format();
        return Value::make_bool(s.size() >= p.size() && s.compare(0, p.size(), p) == 0);
    }
    if (fn_name == "text_ends_with" && args.size() >= 2) {
        std::string s = args[0].format(), p = args[1].format();
        return Value::make_bool(s.size() >= p.size() && s.compare(s.size() - p.size(), p.size(), p) == 0);
    }
    if (fn_name == "text_replace" && args.size() >= 3) {
        std::string s = args[0].format(), from = args[1].format(), to = args[2].format();
        if (!from.empty()) {
            size_t pos = 0;
            while ((pos = s.find(from, pos)) != std::string::npos) {
                s.replace(pos, from.size(), to);
                pos += to.size();
            }
        }
        return Value::make_string(std::move(s));
    }

    // Generation 2 List & Map stdlib builtins
    if (fn_name == "list_push" && args.size() >= 2 && args[0].kind == ValueKind::List && args[0].list_val) {
        args[0].list_val->push_back(args[1]);
        return args[0];
    }
    if (fn_name == "list_pop" && !args.empty() && args[0].kind == ValueKind::List && args[0].list_val) {
        if (args[0].list_val->empty()) return Value::make_void();
        Value back = args[0].list_val->back();
        args[0].list_val->pop_back();
        return back;
    }
    if (fn_name == "list_contains" && args.size() >= 2 && args[0].kind == ValueKind::List && args[0].list_val) {
        std::string target = args[1].format();
        for (const auto& item : *args[0].list_val) {
            if (item.format() == target) return Value::make_bool(true);
        }
        return Value::make_bool(false);
    }
    if (fn_name == "list_reverse" && !args.empty() && args[0].kind == ValueKind::List && args[0].list_val) {
        std::vector<Value> rev(args[0].list_val->rbegin(), args[0].list_val->rend());
        return Value::make_list(std::move(rev));
    }
    if (fn_name == "map_new") {
        return Value::make_map({});
    }
    if (fn_name == "map_set" && args.size() >= 3 && args[0].kind == ValueKind::Map && args[0].map_val) {
        (*args[0].map_val)[args[1].format()] = args[2];
        return args[0];
    }
    if (fn_name == "map_get" && args.size() >= 2 && args[0].kind == ValueKind::Map && args[0].map_val) {
        auto it = args[0].map_val->find(args[1].format());
        if (it != args[0].map_val->end()) return it->second;
        return args.size() >= 3 ? args[2] : Value::make_void();
    }
    if (fn_name == "map_has" && args.size() >= 2 && args[0].kind == ValueKind::Map && args[0].map_val) {
        return Value::make_bool(args[0].map_val->count(args[1].format()) > 0);
    }
    if (fn_name == "map_keys" && !args.empty() && args[0].kind == ValueKind::Map && args[0].map_val) {
        std::vector<Value> keys;
        for (const auto& [k, _] : *args[0].map_val) keys.push_back(Value::make_string(k));
        return Value::make_list(std::move(keys));
    }
    if (fn_name == "map_len" && !args.empty() && args[0].kind == ValueKind::Map && args[0].map_val) {
        return Value::make_int(static_cast<int64_t>(args[0].map_val->size()));
    }
    if (fn_name == "map_remove" && args.size() >= 2 && args[0].kind == ValueKind::Map && args[0].map_val) {
        return Value::make_bool(args[0].map_val->erase(args[1].format()) > 0);
    }

    // Generation 2 JSON & Testing builtins
    if (fn_name == "json_stringify" && !args.empty()) {
        auto to_json = [&](auto&& self, const Value& v) -> std::string {
            switch (v.kind) {
                case ValueKind::Void: return "null";
                case ValueKind::Bool: return v.bool_val ? "true" : "false";
                case ValueKind::Int: return std::to_string(v.int_val);
                case ValueKind::Float: return format_double_clean(v.float_val);
                case ValueKind::String: return "\"" + json_escape(v.str_val) + "\"";
                case ValueKind::List: {
                    std::ostringstream oss;
                    oss << "[";
                    if (v.list_val) {
                        for (size_t i = 0; i < v.list_val->size(); ++i) {
                            if (i > 0) oss << ",";
                            oss << self(self, (*v.list_val)[i]);
                        }
                    }
                    oss << "]";
                    return oss.str();
                }
                case ValueKind::Map: {
                    std::ostringstream oss;
                    oss << "{";
                    if (v.map_val) {
                        size_t i = 0;
                        for (const auto& [k, mv] : *v.map_val) {
                            if (i++ > 0) oss << ",";
                            oss << "\"" << json_escape(k) << "\":" << self(self, mv);
                        }
                    }
                    oss << "}";
                    return oss.str();
                }
                case ValueKind::Struct: {
                    std::ostringstream oss;
                    oss << "{";
                    if (v.struct_val) {
                        size_t i = 0;
                        for (const auto& [k, fv] : v.struct_val->fields) {
                            if (i++ > 0) oss << ",";
                            oss << "\"" << json_escape(k) << "\":" << self(self, fv);
                        }
                    }
                    oss << "}";
                    return oss.str();
                }
                case ValueKind::Tensor: return "\"" + json_escape(v.format()) + "\"";
            }
            return "null";
        };
        return Value::make_string(to_json(to_json, args[0]));
    }
    if (fn_name == "json_parse" && !args.empty()) {
        try {
            JParser jp(args[0].format());
            JVal jv = jp.parse();
            auto from_json = [&](auto&& self, const JVal& node) -> Value {
                switch (node.type) {
                    case JType::Null: return Value::make_void();
                    case JType::Bool: return Value::make_bool(node.b);
                    case JType::String: return Value::make_string(node.str);
                    case JType::Number:
                        if (std::fabs(node.num - static_cast<double>(node.inum)) > 1e-12)
                            return Value::make_float(node.num);
                        return Value::make_int(node.inum);
                    case JType::Array: {
                        std::vector<Value> items;
                        for (const auto& elem : node.arr) items.push_back(self(self, elem));
                        return Value::make_list(std::move(items));
                    }
                    case JType::Object: {
                        std::map<std::string, Value> entries;
                        for (const auto& [k, val] : node.obj) entries[k] = self(self, val);
                        return Value::make_map(std::move(entries));
                    }
                }
                return Value::make_void();
            };
            return from_json(from_json, jv);
        } catch (const std::exception& e) {
            throw ObstacleRaisedException(
                Value::make_struct("Error", "struct", {"message"},
                                   {{"message", Value::make_string(std::string("JSON parse error: ") + e.what())}}),
                line, col);
        }
    }
    if (fn_name == "assert_eq" && args.size() >= 2) {
        if (args[0].format() != args[1].format()) {
            std::string msg = "Assertion failed: expected " + args[1].format() + ", got " + args[0].format();
            throw ObstacleRaisedException(
                Value::make_struct("Error", "struct", {"message"}, {{"message", Value::make_string(msg)}}),
                line, col);
        }
        return Value::make_bool(true);
    }
    if (fn_name == "assert_true" && !args.empty()) {
        if (!args[0].is_truthy()) {
            std::string msg = args.size() >= 2 ? args[1].format() : "Assertion failed: expected true";
            throw ObstacleRaisedException(
                Value::make_struct("Error", "struct", {"message"}, {{"message", Value::make_string(msg)}}),
                line, col);
        }
        return Value::make_bool(true);
    }

    throw VMRuntimeException(OBS_STATUS_RUNTIME_ERROR,
                             "[RuntimeError] " + filename_ + ":" + std::to_string(line) + ":" +
                             std::to_string(col) + ": Unknown function '" + fn_name + "'");
}

std::string VirtualMachine::build_execution_json(const Value& return_val) const {
    std::ostringstream oss;
    oss << "{";
    oss << "\"stdout\":[";
    for (size_t i = 0; i < stdout_lines_.size(); ++i) {
        if (i > 0) oss << ",";
        oss << "\"" << json_escape(stdout_lines_[i]) << "\"";
    }
    oss << "],";
    oss << "\"output_text\":\"" << json_escape(stdout_text_) << "\",";
    oss << "\"return_value\":\"" << json_escape(return_val.format()) << "\",";
    oss << "\"step_count\":" << step_count_ << ",";
    oss << "\"globals\":{";
    size_t gi = 0;
    for (const auto& [k, v] : globals_) {
        if (gi++ > 0) oss << ",";
        oss << "\"" << json_escape(k) << "\":\"" << json_escape(v.format()) << "\"";
    }
    oss << "}";

    if (has_engine_activity_) {
        oss << ",\"engine_state\":{";
        oss << "\"simulation_ticks\":" << sim_ticks_ << ",";
        oss << "\"simulation_time_sec\":" << format_double_clean(sim_time_sec_) << ",";
        std::ostringstream hex_oss;
        hex_oss << "0x" << std::hex << std::setw(8) << std::setfill('0') << deterministic_checksum_;
        oss << "\"deterministic_checksum\":\"" << hex_oss.str() << "\",";

        oss << "\"worlds\":[";
        size_t wi = 0;
        for (const auto& [k, v] : globals_) {
            if (v.kind == ValueKind::Struct && v.struct_val && v.struct_val->type_name == "World") {
                if (wi++ > 0) oss << ",";
                oss << "{\"name\":\"" << json_escape(k) << "\","
                    << "\"physics\":\"" << json_escape(v.struct_val->fields["physics"].format()) << "\","
                    << "\"terrain\":\"" << json_escape(v.struct_val->fields["terrain"].format()) << "\","
                    << "\"weather\":\"" << json_escape(v.struct_val->fields["weather"].format()) << "\","
                    << "\"tick_count\":" << v.struct_val->fields["tick_count"].int_val << "}";
            }
        }
        oss << "],\"agents\":[";
        size_t ai = 0;
        for (const auto& [k, v] : globals_) {
            if (v.kind == ValueKind::Struct && v.struct_val && v.struct_val->type_name == "Agent") {
                if (ai++ > 0) oss << ",";
                oss << "{\"name\":\"" << json_escape(k) << "\","
                    << "\"control\":\"" << json_escape(v.struct_val->fields["control"].format()) << "\","
                    << "\"goal\":\"" << json_escape(v.struct_val->fields["goal"].format()) << "\","
                    << "\"memory_count\":" << v.struct_val->fields["memory_count"].int_val << "}";
            }
        }
        oss << "],\"npcs\":[";
        size_t ni = 0;
        for (const auto& [k, v] : globals_) {
            if (v.kind == ValueKind::Struct && v.struct_val && v.struct_val->type_name == "NPC") {
                if (ni++ > 0) oss << ",";
                oss << "{\"name\":\"" << json_escape(k) << "\","
                    << "\"behavior\":\"" << json_escape(v.struct_val->fields["behavior"].format()) << "\","
                    << "\"state\":\"" << json_escape(v.struct_val->fields["state"].format()) << "\","
                    << "\"last_action\":\"" << json_escape(v.struct_val->fields["last_action"].format()) << "\"}";
            }
        }
        oss << "],\"ecs_entities\":[";
        for (size_t i = 0; i < ecs_entities_.size(); ++i) {
            if (i > 0) oss << ",";
            const auto& e = ecs_entities_[i];
            oss << "{\"id\":" << e.id << ",\"name\":\"" << json_escape(e.name) << "\","
                << "\"tag\":\"" << json_escape(e.tag) << "\","
                << "\"position\":[" << format_double_clean(e.x) << "," << format_double_clean(e.y) << "," << format_double_clean(e.z) << "],"
                << "\"velocity\":[" << format_double_clean(e.vx) << "," << format_double_clean(e.vy) << "," << format_double_clean(e.vz) << "]}";
        }
        oss << "],\"permission_audit_log\":[";
        for (size_t i = 0; i < audit_log_.size(); ++i) {
            if (i > 0) oss << ",";
            const auto& a = audit_log_[i];
            oss << "{\"tick\":" << a.tick << ",\"subject\":\"" << json_escape(a.subject) << "\","
                << "\"action\":\"" << json_escape(a.action) << "\","
                << "\"allowed\":" << (a.allowed ? "true" : "false") << ","
                << "\"reason\":\"" << json_escape(a.reason) << "\"}";
        }
        oss << "]}";
    }

    oss << "}";
    return oss.str();
}

} // namespace obstacle::vm

// ============================================================================
// C ABI Wrapper Implementation
// ============================================================================

struct ObsVmContext {
    obstacle::vm::VirtualMachine vm;
};

extern "C" {

uint32_t obs_vm_abi_version(void) {
    return OBS_ABI_VERSION;
}

const char* obs_vm_version_string(void) {
    return "OBSTACLE Native C++20 OBIR Virtual Machine v0.2.0 (ABI v1.0.0)";
}

ObsVmContext* obs_vm_create(void) {
    try {
        return new ObsVmContext();
    } catch (...) {
        return nullptr;
    }
}

void obs_vm_destroy(ObsVmContext* ctx) {
    delete ctx;
}

int32_t obs_vm_validate_obir(ObsVmContext* ctx, const char* obir_payload) {
    if (!ctx || !obir_payload) return OBS_STATUS_ABI_INVALID_ARG;
    std::string err;
    return static_cast<int32_t>(ctx->vm.validate_payload(obir_payload, err, nullptr));
}

int32_t obs_vm_execute_obir(ObsVmContext* ctx, const char* obir_payload, const char* source_filename) {
    if (!ctx || !obir_payload) return OBS_STATUS_ABI_INVALID_ARG;
    std::string fname = source_filename ? source_filename : "<module>";
    return static_cast<int32_t>(ctx->vm.execute_payload(obir_payload, fname));
}

const char* obs_vm_get_stdout(const ObsVmContext* ctx) {
    if (!ctx) return "";
    return ctx->vm.get_stdout().c_str();
}

const char* obs_vm_get_execution_json(const ObsVmContext* ctx) {
    if (!ctx) return "{}";
    return ctx->vm.get_execution_json().c_str();
}

const char* obs_vm_get_last_error(const ObsVmContext* ctx) {
    if (!ctx) return "";
    return ctx->vm.get_last_error().c_str();
}

uint64_t obs_vm_get_step_count(const ObsVmContext* ctx) {
    if (!ctx) return 0;
    return ctx->vm.get_step_count();
}

} // extern "C"
