cmake_minimum_required(VERSION 3.16)
project(obstacle_cpp_runtime VERSION 0.2.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(CMAKE_WINDOWS_EXPORT_ALL_SYMBOLS ON)

# Unify output directories across single-config (Ninja/Make) and multi-config (Visual Studio) generators
set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR})
set(CMAKE_LIBRARY_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR})
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR})
foreach(OUTPUTCONFIG DEBUG RELEASE RELWITHDEBINFO MINSIZEREL)
    set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY_${OUTPUTCONFIG} ${CMAKE_BINARY_DIR})
    set(CMAKE_LIBRARY_OUTPUT_DIRECTORY_${OUTPUTCONFIG} ${CMAKE_BINARY_DIR})
    set(CMAKE_RUNTIME_OUTPUT_DIRECTORY_${OUTPUTCONFIG} ${CMAKE_BINARY_DIR})
endforeach()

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
if(WIN32)
    # Prevent Windows MSVC DLL import library (.lib) from colliding with static obstacle_vm.lib
    set_target_properties(obstacle_vm_shared PROPERTIES OUTPUT_NAME obstacle_vm_shared)
else()
    set_target_properties(obstacle_vm_shared PROPERTIES OUTPUT_NAME obstacle_vm)
endif()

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
