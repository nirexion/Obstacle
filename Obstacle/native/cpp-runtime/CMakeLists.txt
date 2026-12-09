cmake_minimum_required(VERSION 3.16)
project(obstacle_cpp_runtime VERSION 0.2.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

if(MSVC)
    add_compile_options(/W4 /EHsc)
else()
    add_compile_options(-Wall -Wextra -Wpedantic -O2)
endif()

include_directories(
    ${CMAKE_CURRENT_SOURCE_DIR}/../include
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)

# Static and Shared C++20 Runtime & OBIR Virtual Machine libraries
add_library(obstacle_vm_static STATIC
    src/vm.cpp
)
set_target_properties(obstacle_vm_static PROPERTIES OUTPUT_NAME obstacle_vm)

add_library(obstacle_vm_shared SHARED
    src/vm.cpp
)
set_target_properties(obstacle_vm_shared PROPERTIES OUTPUT_NAME obstacle_vm)

# Standalone C++ OBIR VM executable (`obs-vm`)
add_executable(obs-vm
    src/obs_vm_main.cpp
)
target_link_libraries(obs-vm PRIVATE obstacle_vm_static)

# C++20 Unit & C ABI Test Executable (`test_cpp_vm`)
enable_testing()
add_executable(test_cpp_vm
    tests/test_cpp_vm.cpp
)
target_link_libraries(test_cpp_vm PRIVATE obstacle_vm_static)
add_test(NAME cpp_vm_and_abi_suite COMMAND test_cpp_vm)
