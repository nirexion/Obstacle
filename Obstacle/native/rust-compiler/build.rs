use std::env;
use std::path::PathBuf;
use std::process::Command;

fn main() {
    let manifest_dir = PathBuf::from(env::var("CARGO_MANIFEST_DIR").unwrap());
    let cpp_dir = manifest_dir.join("../cpp-runtime");
    let cpp_build_dir = cpp_dir.join("build");

    println!("cargo:rerun-if-changed=../include/obstacle_abi.h");
    println!("cargo:rerun-if-changed=../cpp-runtime/include/obstacle_vm.hpp");
    println!("cargo:rerun-if-changed=../cpp-runtime/src/vm.cpp");

    // Ensure the C++20 runtime static library (`libobstacle_vm.a` or `obstacle_vm.lib`) is built via CMake
    let unix_lib = cpp_build_dir.join("libobstacle_vm.a");
    let win_lib = cpp_build_dir.join("obstacle_vm.lib");
    let win_rel_lib = cpp_build_dir.join("Release").join("obstacle_vm.lib");
    if !unix_lib.exists() && !win_lib.exists() && !win_rel_lib.exists() {
        let status_cfg = Command::new("cmake")
            .arg("-S")
            .arg(&cpp_dir)
            .arg("-B")
            .arg(&cpp_build_dir)
            .status()
            .expect("Failed to run cmake configuration for C++ runtime");
        assert!(status_cfg.success(), "CMake configuration failed");

        let status_bld = Command::new("cmake")
            .arg("--build")
            .arg(&cpp_build_dir)
            .arg("--config")
            .arg("Release")
            .status()
            .expect("Failed to build C++ runtime via cmake");
        assert!(status_bld.success(), "CMake build failed");
    }

    println!("cargo:rustc-link-search=native={}", cpp_build_dir.display());
    println!(
        "cargo:rustc-link-search=native={}",
        cpp_build_dir.join("Release").display()
    );
    println!(
        "cargo:rustc-link-search=native={}",
        cpp_build_dir.join("Debug").display()
    );
    println!("cargo:rustc-link-lib=static=obstacle_vm");
    if cfg!(target_os = "windows") {
        // MSVC links C++ runtime automatically; MinGW needs stdc++
        if cfg!(target_env = "gnu") {
            println!("cargo:rustc-link-lib=dylib=stdc++");
        }
    } else {
        println!("cargo:rustc-link-lib=dylib=stdc++");
        println!("cargo:rustc-link-lib=dylib=m");
    }
}
