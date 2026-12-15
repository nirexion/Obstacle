"""OBSTACLE Generation 3 Code Generation Backends (Native C++20 AOT & LLVM IR Emitter)."""

from compiler.codegen.native_aot import (
    LLVMIRGenerator,
    NativeAOTCompiler,
    NativeBuildResult,
    compile_program_to_native,
    emit_cpp_source,
    emit_llvm_ir,
)

__all__ = [
    "LLVMIRGenerator",
    "NativeAOTCompiler",
    "NativeBuildResult",
    "compile_program_to_native",
    "emit_cpp_source",
    "emit_llvm_ir",
]
