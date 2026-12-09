#include "obstacle_abi.h"
#include "obstacle_vm.hpp"

#include <fstream>
#include <iostream>
#include <sstream>
#include <string>

static std::string read_file_content(const std::string& path) {
    std::ifstream ifs(path);
    if (!ifs.is_open()) {
        throw std::runtime_error("Cannot open file: " + path);
    }
    std::ostringstream oss;
    oss << ifs.rdbuf();
    return oss.str();
}

static std::string basename_only(const std::string& path) {
    size_t pos = path.find_last_of("/\\");
    return (pos == std::string::npos) ? path : path.substr(pos + 1);
}

int main(int argc, char** argv) {
    if (argc < 2) {
        std::cerr << "Usage: obs-vm <run|check|--version> [file.obir] [--json]\n";
        return 1;
    }

    std::string cmd = argv[1];
    if (cmd == "--version" || cmd == "-v") {
        std::cout << obs_vm_version_string() << "\n";
        return 0;
    }

    if (argc < 3) {
        std::cerr << "[OBIRError] Missing .obir file path for command '" << cmd << "'\n";
        return 1;
    }

    std::string filepath = argv[2];
    bool json_mode = false;
    for (int i = 3; i < argc; ++i) {
        if (std::string(argv[i]) == "--json") json_mode = true;
    }

    std::string payload;
    try {
        payload = read_file_content(filepath);
    } catch (const std::exception& e) {
        std::cerr << "[OBIRError] " << e.what() << "\n";
        return 1;
    }

    ObsVmContext* ctx = obs_vm_create();
    if (!ctx) {
        std::cerr << "[RuntimeError] Failed to allocate C++ VM context\n";
        return 1;
    }

    int exit_code = 0;
    if (cmd == "check" || cmd == "validate") {
        int32_t rc = obs_vm_validate_obir(ctx, payload.c_str());
        if (rc != OBS_STATUS_OK) {
            std::cerr << "[OBIRError] Invalid OBIR file: " << filepath << "\n";
            exit_code = 1;
        } else {
            std::cout << "[OK] " << basename_only(filepath) << ": C++20 OBIR Virtual Machine validation passed (0 errors).\n";
        }
    } else if (cmd == "run") {
        std::string bname = basename_only(filepath);
        int32_t rc = obs_vm_execute_obir(ctx, payload.c_str(), bname.c_str());
        if (rc != OBS_STATUS_OK) {
            std::string err = obs_vm_get_last_error(ctx);
            if (json_mode) {
                std::cout << "{\"success\":false,\"error\":\"" << err << "\"}\n";
            } else {
                std::cerr << err << "\n";
            }
            exit_code = 1;
        } else {
            if (json_mode) {
                std::cout << obs_vm_get_execution_json(ctx) << "\n";
            } else {
                std::string out = obs_vm_get_stdout(ctx);
                if (!out.empty()) {
                    std::cout << out << "\n";
                }
            }
        }
    } else {
        std::cerr << "Unknown obs-vm subcommand: " << cmd << "\n";
        exit_code = 1;
    }

    obs_vm_destroy(ctx);
    return exit_code;
}
