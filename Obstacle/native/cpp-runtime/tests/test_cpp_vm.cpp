#include "obstacle_abi.h"
#include "obstacle_vm.hpp"

#include <cassert>
#include <cstring>
#include <iostream>
#include <string>

static int tests_run = 0;
static int tests_passed = 0;

#define ASSERT_TRUE(cond, msg) \
    do { \
        ++tests_run; \
        if (!(cond)) { \
            std::cerr << "[FAIL] " << msg << " (line " << __LINE__ << ")\n"; \
            return 1; \
        } \
        ++tests_passed; \
    } while (0)

int main() {
    // 1. Verify C ABI version contract
    ASSERT_TRUE(obs_vm_abi_version() == OBS_ABI_VERSION, "C ABI version matches 0x00010000");

    ObsVmContext* ctx = obs_vm_create();
    ASSERT_TRUE(ctx != nullptr, "obs_vm_create allocates VM context");

    // 2. Execute arithmetic + print OBIR payload via C ABI
    const char* valid_obir = R"({
        "obir_version": "0.1.0",
        "module": "TestMath",
        "functions": [],
        "instructions": [
            {"op": "CONST_INT", "dst": "%r0", "args": ["10"], "line": 1, "column": 1},
            {"op": "CONST_INT", "dst": "%r1", "args": ["20"], "line": 2, "column": 1},
            {"op": "ADD", "dst": "%r2", "args": ["%r0", "%r1"], "line": 3, "column": 1},
            {"op": "CALL", "dst": "%r3", "args": ["print", "%r2"], "line": 4, "column": 1},
            {"op": "HALT", "dst": null, "args": [], "line": 5, "column": 1}
        ]
    })";

    ASSERT_TRUE(obs_vm_validate_obir(ctx, valid_obir) == OBS_STATUS_OK, "Valid OBIR passes validation");
    ASSERT_TRUE(obs_vm_execute_obir(ctx, valid_obir, "test_math.obs") == OBS_STATUS_OK, "Valid OBIR executes cleanly");
    ASSERT_TRUE(std::string(obs_vm_get_stdout(ctx)) == "30", "10 + 20 prints 30");
    ASSERT_TRUE(obs_vm_get_step_count(ctx) == 5, "Step count is 5 instructions");

    // 3. Reject malformed OBIR opcode safely
    const char* bad_obir = R"({
        "obir_version": "0.1.0",
        "module": "BadModule",
        "functions": [],
        "instructions": [
            {"op": "UNKNOWN_OP", "dst": "%r0", "args": ["1"], "line": 1, "column": 1}
        ]
    })";
    ASSERT_TRUE(obs_vm_validate_obir(ctx, bad_obir) == OBS_STATUS_OBIR_VALIDATION_ERR,
                "Malformed opcode is rejected with OBS_STATUS_OBIR_VALIDATION_ERR");

    // 4. Verify runtime division-by-zero diagnostic formatting
    const char* div_zero_obir = R"({
        "obir_version": "0.1.0",
        "module": "DivZero",
        "functions": [],
        "instructions": [
            {"op": "CONST_INT", "dst": "%r0", "args": ["42"], "line": 6, "column": 1},
            {"op": "CONST_INT", "dst": "%r1", "args": ["0"], "line": 6, "column": 5},
            {"op": "DIV", "dst": "%r2", "args": ["%r0", "%r1"], "line": 7, "column": 7},
            {"op": "HALT", "dst": null, "args": [], "line": 8, "column": 1}
        ]
    })";
    ASSERT_TRUE(obs_vm_execute_obir(ctx, div_zero_obir, "err_runtime_div_zero.obs") == OBS_STATUS_RUNTIME_ERROR,
                "Division by zero returns OBS_STATUS_RUNTIME_ERROR");
    std::string err_msg = obs_vm_get_last_error(ctx);
    ASSERT_TRUE(err_msg.find("[RuntimeError] err_runtime_div_zero.obs:7:7: Division by zero") != std::string::npos,
                "Division by zero diagnostic includes file:line:col");

    // 5. Verify Generation 1 AGI & ECS Deterministic Simulation in C++ VM
    const char* agi_obir = R"({
        "obir_version": "0.1.0",
        "module": "AgiTest",
        "functions": [],
        "instructions": [
            {"op": "CONST_STR", "dst": "%r0", "args": ["\"enabled\""], "line": 1, "column": 1},
            {"op": "DECL_ENGINE", "dst": "SimWorld", "args": ["world", "physics=%r0"], "line": 1, "column": 1},
            {"op": "LOAD_VAR", "dst": "%r1", "args": ["SimWorld"], "line": 2, "column": 1},
            {"op": "CONST_STR", "dst": "%r2", "args": ["\"Scout\""], "line": 2, "column": 1},
            {"op": "CONST_FLOAT", "dst": "%r3", "args": ["10.0"], "line": 2, "column": 1},
            {"op": "CONST_FLOAT", "dst": "%r4", "args": ["0.0"], "line": 2, "column": 1},
            {"op": "CONST_FLOAT", "dst": "%r5", "args": ["5.0"], "line": 2, "column": 1},
            {"op": "CONST_FLOAT", "dst": "%r6", "args": ["2.0"], "line": 2, "column": 1},
            {"op": "CONST_FLOAT", "dst": "%r7", "args": ["0.0"], "line": 2, "column": 1},
            {"op": "CONST_FLOAT", "dst": "%r8", "args": ["1.0"], "line": 2, "column": 1},
            {"op": "CALL", "dst": "%r9", "args": ["spawn_dynamic_actor", "%r1", "%r2", "%r3", "%r4", "%r5", "%r6", "%r7", "%r8"], "line": 2, "column": 1},
            {"op": "CONST_INT", "dst": "%r10", "args": ["60"], "line": 3, "column": 1},
            {"op": "CALL", "dst": "%r11", "args": ["step_deterministic_60hz", "%r1", "%r10"], "line": 3, "column": 1},
            {"op": "CALL", "dst": "%r12", "args": ["ecs_get_position", "%r1", "%r9"], "line": 4, "column": 1},
            {"op": "CALL", "dst": "%r13", "args": ["print", "%r12"], "line": 5, "column": 1},
            {"op": "HALT", "dst": null, "args": [], "line": 6, "column": 1}
        ]
    })";
    ASSERT_TRUE(obs_vm_execute_obir(ctx, agi_obir, "agi_sim.obs") == OBS_STATUS_OK,
                "AGI + ECS simulation executes cleanly in C++ VM");
    std::string sim_out = obs_vm_get_stdout(ctx);
    ASSERT_TRUE(sim_out.find("Vec3(") != std::string::npos, "ECS position returns Vec3 struct");

    // 6. Verify Generation 2 OBIR opcodes (RANGE, CAST, TRY_BEGIN/RAISE/LOAD_ERR, TRY_UNWRAP, defaults, Map/JSON)
    const char* gen2_obir = R"({
        "obir_version": "0.1.0",
        "module": "Gen2NativeTest",
        "functions": [
            {
                "name": "greet",
                "params": ["name", "prefix"],
                "param_defaults": [null, {"type": "String", "value": "Hello"}],
                "return_type": "Text",
                "instructions": [
                    {"op": "LOAD", "dst": "%r0", "args": ["prefix"], "line": 2, "column": 1},
                    {"op": "CONST_STR", "dst": "%r1", "args": ["\" \""], "line": 2, "column": 1},
                    {"op": "ADD", "dst": "%r2", "args": ["%r0", "%r1"], "line": 2, "column": 1},
                    {"op": "LOAD", "dst": "%r3", "args": ["name"], "line": 2, "column": 1},
                    {"op": "ADD", "dst": "%r4", "args": ["%r2", "%r3"], "line": 2, "column": 1},
                    {"op": "RET", "dst": null, "args": ["%r4"], "line": 2, "column": 1}
                ]
            },
            {
                "name": "check_ok",
                "params": ["flag"],
                "return_type": "Result",
                "instructions": [
                    {"op": "LOAD", "dst": "%r0", "args": ["flag"], "line": 5, "column": 1},
                    {"op": "BRANCH_FALSE", "dst": null, "args": ["%r0", "L_err"], "line": 5, "column": 1},
                    {"op": "CONST_INT", "dst": "%r1", "args": ["21"], "line": 6, "column": 1},
                    {"op": "CALL", "dst": "%r2", "args": ["Ok", "%r1"], "line": 6, "column": 1},
                    {"op": "TRY_UNWRAP", "dst": "%r3", "args": ["%r2"], "line": 7, "column": 1},
                    {"op": "CONST_INT", "dst": "%r4", "args": ["2"], "line": 7, "column": 1},
                    {"op": "MUL", "dst": "%r5", "args": ["%r3", "%r4"], "line": 7, "column": 1},
                    {"op": "CALL", "dst": "%r6", "args": ["Ok", "%r5"], "line": 7, "column": 1},
                    {"op": "RET", "dst": null, "args": ["%r6"], "line": 7, "column": 1},
                    {"op": "LABEL", "dst": "L_err", "args": [], "line": 8, "column": 1},
                    {"op": "CONST_STR", "dst": "%r7", "args": ["\"bad_flag\""], "line": 9, "column": 1},
                    {"op": "CALL", "dst": "%r8", "args": ["Err", "%r7"], "line": 9, "column": 1},
                    {"op": "TRY_UNWRAP", "dst": "%r9", "args": ["%r8"], "line": 10, "column": 1},
                    {"op": "RET", "dst": null, "args": ["%r9"], "line": 10, "column": 1}
                ]
            }
        ],
        "instructions": [
            {"op": "CONST_INT", "dst": "%r0", "args": ["1"], "line": 12, "column": 1},
            {"op": "CONST_INT", "dst": "%r1", "args": ["4"], "line": 12, "column": 1},
            {"op": "RANGE", "dst": "%r2", "args": ["%r0", "%r1", "true"], "line": 12, "column": 1},
            {"op": "CALL", "dst": "%r3", "args": ["sum", "%r2"], "line": 12, "column": 1},
            {"op": "CAST", "dst": "%r4", "args": ["%r3", "Int"], "line": 12, "column": 1},
            {"op": "CONST_STR", "dst": "%r5", "args": ["\"Ada\""], "line": 13, "column": 1},
            {"op": "CALL", "dst": "%r6", "args": ["greet", "name=%r5"], "line": 13, "column": 1},
            {"op": "CALL", "dst": "%r7", "args": ["text_upper", "%r6"], "line": 13, "column": 1},
            {"op": "TRY_BEGIN", "dst": null, "args": ["L_rescue"], "line": 14, "column": 1},
            {"op": "CONST_STR", "dst": "%r8", "args": ["\"boom_cpp\""], "line": 15, "column": 1},
            {"op": "RAISE", "dst": null, "args": ["%r8"], "line": 15, "column": 1},
            {"op": "TRY_END", "dst": null, "args": [], "line": 16, "column": 1},
            {"op": "JUMP", "dst": null, "args": ["L_after"], "line": 16, "column": 1},
            {"op": "LABEL", "dst": "L_rescue", "args": [], "line": 17, "column": 1},
            {"op": "LOAD_ERR", "dst": "%r9", "args": [], "line": 17, "column": 1},
            {"op": "GET_FIELD", "dst": "%r10", "args": ["%r9", "message"], "line": 17, "column": 1},
            {"op": "LABEL", "dst": "L_after", "args": [], "line": 18, "column": 1},
            {"op": "CONST_BOOL", "dst": "%r11", "args": ["true"], "line": 19, "column": 1},
            {"op": "CALL", "dst": "%r12", "args": ["check_ok", "%r11"], "line": 19, "column": 1},
            {"op": "CALL", "dst": "%r13", "args": ["unwrap", "%r12"], "line": 19, "column": 1},
            {"op": "CALL", "dst": "%r14", "args": ["map_new"], "line": 20, "column": 1},
            {"op": "CONST_STR", "dst": "%r15", "args": ["\"v\""], "line": 20, "column": 1},
            {"op": "CALL", "dst": "%r16", "args": ["map_set", "%r14", "%r15", "%r13"], "line": 20, "column": 1},
            {"op": "CALL", "dst": "%r17", "args": ["json_stringify", "%r14"], "line": 21, "column": 1},
            {"op": "CALL", "dst": "%r18", "args": ["show", "%r4", "%r7", "%r10", "%r17"], "line": 22, "column": 1},
            {"op": "HALT", "dst": null, "args": [], "line": 23, "column": 1}
        ]
    })";
    ASSERT_TRUE(obs_vm_validate_obir(ctx, gen2_obir) == OBS_STATUS_OK,
                "Generation 2 OBIR passes validation in C++ VM");
    ASSERT_TRUE(obs_vm_execute_obir(ctx, gen2_obir, "gen2_native.obs") == OBS_STATUS_OK,
                "Generation 2 OBIR executes cleanly in C++ VM");
    std::string g2_out = obs_vm_get_stdout(ctx);
    ASSERT_TRUE(g2_out == "10 HELLO ADA boom_cpp {\"v\":42}",
                "Generation 2 C++ VM produces exact expected output for RANGE/CAST/defaults/RAISE/TRY_UNWRAP/Map/JSON");

    obs_vm_destroy(ctx);
    std::cout << "[PASS] C++20 OBIR Virtual Machine & C ABI test suite (" << tests_passed << "/" << tests_run << " assertions passed)\n";
    return 0;
}
