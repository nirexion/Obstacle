# OBSTACLE Programming Language (`.obs`)

- **Project Identity**: OBSTACLE
- **Source File Extension**: `.obs`
- **Package Extension**: `.obspkg`
- **CLI Command**: `obs`
- **Package Manager**: `obspkg`
- **Intermediate Representation**: `OBIR`
- **AI Framework**: OBSTACLE Intelligence

OBSTACLE is an independent, statically-typed, general-purpose and AI-native programming language combining Python-like indentation readability with explicit static typing, systems-programming safety, and a typed Intermediate Representation (`OBIR`).

## Repository Architecture (Implemented Components)

```text
Obstacle/
├── README.md
├── LICENSE
├── CONTRIBUTING.md
├── pyproject.toml
├── DEVELOPMENT_STATUS.md
├── docs/
│   ├── language-spec.md
│   ├── syntax.md
│   ├── grammar.ebnf
│   ├── compiler-design.md
│   └── type-system.md
├── compiler/
│   ├── __init__.py
│   ├── diagnostics/
│   │   ├── __init__.py
│   │   └── errors.py
│   ├── lexer/
│   │   ├── __init__.py
│   │   ├── tokens.py
│   │   └── lexer.py
│   ├── parser/
│   │   ├── __init__.py
│   │   ├── ast_nodes.py
│   │   └── parser.py
│   ├── semantic/
│   │   ├── __init__.py
│   │   └── analyzer.py
│   └── ir/
│       ├── __init__.py
│       └── obir.py
├── runtime/
│   ├── __init__.py
│   └── interpreter.py
├── cli/
│   ├── __init__.py
│   └── obs.py
├── examples/
│   ├── hello.obs
│   ├── acceptance_sum.obs
│   ├── factorial.obs
│   └── loops.obs
└── tests/
    ├── __init__.py
    ├── test_lexer.py
    └── test_compiler.py
```

## Quick Start

Run the automated test suite:

```bash
PYTHONPATH=Obstacle python3 -m unittest discover -s Obstacle/tests -v
```

Run an OBSTACLE source file via the `obs` CLI:

```bash
PYTHONPATH=Obstacle python3 -m cli.obs run Obstacle/examples/hello.obs
PYTHONPATH=Obstacle python3 -m cli.obs inspect Obstacle/examples/factorial.obs
```
