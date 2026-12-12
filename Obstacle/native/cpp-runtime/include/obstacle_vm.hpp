#ifndef OBSTACLE_VM_HPP
#define OBSTACLE_VM_HPP

#include <cstdint>
#include <map>
#include <memory>
#include <string>
#include <unordered_map>
#include <vector>

#include "obstacle_abi.h"

namespace obstacle::vm {

struct OBIRInstruction {
    std::string op;
    std::string dst;
    bool has_dst = false;
    std::vector<std::string> args;
    int line = 1;
    int column = 1;
};

enum class ValueKind {
    Void,
    Int,
    Float,
    Bool,
    String,
    List,
    Map,
    Tensor,
    Struct
};

struct Value;
using ValuePtr = std::shared_ptr<Value>;

struct StructData {
    std::string type_name;
    std::string kind = "struct";
    std::vector<std::string> field_order;
    std::map<std::string, Value> fields;
};

struct TensorData {
    std::vector<int64_t> shape;
    std::vector<double> flat;
};

struct Value {
    ValueKind kind = ValueKind::Void;
    int64_t int_val = 0;
    double float_val = 0.0;
    bool bool_val = false;
    std::string str_val;
    std::shared_ptr<std::vector<Value>> list_val;
    std::shared_ptr<std::map<std::string, Value>> map_val;
    std::shared_ptr<TensorData> tensor_val;
    std::shared_ptr<StructData> struct_val;

    static Value make_void();
    static Value make_int(int64_t v);
    static Value make_float(double v);
    static Value make_bool(bool v);
    static Value make_string(std::string s);
    static Value make_list(std::vector<Value> items);
    static Value make_map(std::map<std::string, Value> entries = {});
    static Value make_tensor_1d(std::vector<double> items);
    static Value make_tensor_2d(int64_t rows, int64_t cols, std::vector<double> flat);
    static Value make_struct(std::string type_name, std::string kind,
                             std::vector<std::string> field_order,
                             std::map<std::string, Value> fields);

    double as_number() const;
    bool is_truthy() const;
    std::string format() const;
};

struct OBIRParamDefault {
    bool has_default = false;
    Value value;
};

struct OBIRFunction {
    std::string name;
    std::vector<std::string> params;
    std::vector<OBIRParamDefault> param_defaults;
    std::string return_type = "Void";
    std::vector<OBIRInstruction> instructions;
};

struct OBIRModule {
    std::string obir_version = "0.1.0";
    std::string module_name = "Main";
    std::vector<OBIRFunction> functions;
    std::vector<OBIRInstruction> instructions;
};

struct ECSEntity {
    int64_t id = 0;
    std::string name;
    std::string tag = "Actor";
    double x = 0.0, y = 0.0, z = 0.0;
    double vx = 0.0, vy = 0.0, vz = 0.0;
    std::vector<std::string> components;
};

struct AuditEntry {
    int64_t tick = 0;
    std::string subject;
    std::string action;
    bool allowed = true;
    std::string reason;
};

struct MemoryEntry {
    int64_t id = 0;
    std::string kind;
    std::string key;
    std::string content;
};

struct SceneNode {
    std::string name;
    std::string mesh;
    double x = 0.0, y = 0.0, z = 0.0;
};

struct SceneGraph {
    std::string name;
    std::vector<SceneNode> nodes;
};

class VirtualMachine {
public:
    static constexpr uint64_t MAX_STEPS = 200000;
    static constexpr size_t MAX_CALL_DEPTH = 128;

    VirtualMachine();
    ~VirtualMachine() = default;

    ObsStatusCode validate_payload(const std::string& payload, std::string& out_error, OBIRModule* out_module = nullptr);
    ObsStatusCode execute_payload(const std::string& payload, const std::string& filename);

    const std::string& get_stdout() const { return stdout_text_; }
    const std::string& get_execution_json() const { return execution_json_; }
    const std::string& get_last_error() const { return last_error_; }
    uint64_t get_step_count() const { return step_count_; }

private:
    uint64_t step_count_ = 0;
    std::string filename_ = "<module>";
    std::vector<std::string> stdout_lines_;
    std::string stdout_text_;
    std::string execution_json_;
    std::string last_error_;
    Value active_error_;

    // Registered custom struct/model layouts
    std::map<std::string, std::vector<std::string>> struct_layouts_;
    std::map<std::string, std::string> struct_kinds_;
    std::map<std::string, OBIRFunction> functions_;

    // Global variable bindings
    std::map<std::string, Value> globals_;

    // Generation 1 AGI & Game Engine native state
    int64_t sim_ticks_ = 0;
    double sim_time_sec_ = 0.0;
    uint32_t deterministic_checksum_ = 0x811c9dc5u;
    int64_t next_entity_id_ = 1;
    std::vector<ECSEntity> ecs_entities_;
    std::vector<AuditEntry> audit_log_;
    std::map<std::string, std::vector<MemoryEntry>> agent_memories_;
    std::map<std::string, SceneGraph> scenes_;
    bool has_engine_activity_ = false;

    void reset_state(const std::string& filename);
    uint32_t update_checksum();
    std::string build_execution_json(const Value& return_val) const;

    Value execute_stream(const std::vector<OBIRInstruction>& instructions,
                         std::map<std::string, Value>& local_vars,
                         const std::vector<Value>& call_args,
                         bool is_global_scope,
                         size_t call_depth);

    Value invoke_call(const std::string& fn_name,
                      const std::vector<Value>& args,
                      const std::map<std::string, Value>& named_args,
                      int line, int col,
                      size_t call_depth);
};

} // namespace obstacle::vm

#endif // OBSTACLE_VM_HPP
