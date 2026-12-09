from setuptools import setup

setup(
    name="obstacle-lang",
    version="0.1.0",
    description="OBSTACLE Generation 1 Programming Language Compiler, Static Type Checker, and OBIR Virtual Machine",
    python_requires=">=3.10",
    packages=[
        "compiler",
        "compiler.diagnostics",
        "compiler.lexer",
        "compiler.parser",
        "compiler.semantic",
        "compiler.ir",
        "compiler.formatter",
        "compiler.modules",
        "runtime",
        "lsp",
        "cli",
    ],
    entry_points={
        "console_scripts": [
            "obs=cli.obs:main",
        ],
    },
)
