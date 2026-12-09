cmake_minimum_required(VERSION 3.16)
project(obstacle_native_ecosystem VERSION 0.2.0 LANGUAGES CXX)

# 1. Build C++20 OBIR Virtual Machine, Runtime Libraries, and CTest Suite
add_subdirectory(cpp-runtime)

# 2. Custom Target to Build Native Rust Compiler (`obs-native`) via Cargo
find_program(CARGO_EXECUTABLE cargo REQUIRED)

add_custom_target(obstacle_rust_compiler ALL
    COMMAND ${CARGO_EXECUTABLE} build --release --manifest-path ${CMAKE_CURRENT_SOURCE_DIR}/rust-compiler/Cargo.toml
    DEPENDS obstacle_vm_static
    WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/rust-compiler
    COMMENT "Building OBSTACLE Native Rust Compiler (obs-native) linked against C++20 libobstacle_vm"
)
