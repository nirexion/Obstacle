# Contributing to OBSTACLE (`CONTRIBUTING.md`)

Thank you for contributing to the **OBSTACLE** programming language (`obstacle-lang`). This guide outlines our engineering standards, compiler verification rules, and pull request workflow.

---

## 1. Engineering Principles

1. **Real Execution Only**: Every language construct accepted by the parser and semantic analyzer must lower to valid **OBIR** instructions (`Obstacle/compiler/ir/obir.py`) and execute inside the **OBIR Virtual Machine** (`Obstacle/runtime/interpreter.py`). Never add mock stubs or AST-only shortcuts that bypass OBIR.
2. **Honest Documentation**: Never document a planned feature as implemented. Update the transparency matrix in `README.md` and `LANGUAGE_SPECIFICATION.md` only after a feature has passing unit and end-to-end CLI tests.
3. **Diagnostic Precision**: Every compiler or runtime error must carry an accurate `SourceLocation(file, line, column)` and use the appropriate error class (`LexerError`, `ParseError`, `TypeError`, `OBIRValidationError`, or `RuntimeError`).

---

## 2. Local Development Setup

Install the compiler CLI and build release artifacts:

```bash
bash scripts/install.sh
```

Run the Python compiler & OBIR test suite (`tests/test_compiler.py` and `tests/test_obir.py`):

```bash
obs test
```

Or run via `unittest` directly from `Obstacle/`:

```bash
PYTHONPATH=Obstacle python3 -m unittest discover -s Obstacle/tests -p "test_*.py" -v
```

Run the TypeScript workbench mirror tests:

```bash
npx --yes tsx --test src/obstacle/compiler.test.ts
```

---

## 3. Adding or Modifying OBIR Opcodes

When introducing a new OBIR instruction:

1. Add the opcode specification `(requires_dst, min_args, max_args)` to `OBIR_OPCODE_SPEC` in `Obstacle/compiler/ir/obir.py`.
2. Implement validation rules in `OBIRModule.validate()` if the instruction introduces new literal formats or label targets.
3. Implement execution semantics in `Interpreter._execute_stream()` in `Obstacle/runtime/interpreter.py`.
4. Document the opcode in `OBIR_SPECIFICATION.md`.
5. Add round-trip serialization, negative malformed-input, and deterministic execution tests in `Obstacle/tests/test_obir.py`.

---

## 4. Pull Request Checklist

Before submitting a pull request:

- [ ] `obs test` passes with zero failures.
- [ ] All example programs in `Obstacle/examples/` pass `obs check`, `obs build`, and `obs run` (or fail with the expected diagnostic for `err_*.obs` negative test programs).
- [ ] Clean installation in an isolated prefix (`PYTHONPATH=""`) succeeds.
- [ ] `LANGUAGE_SPECIFICATION.md`, `GRAMMAR.md`, and `OBIR_SPECIFICATION.md` reflect any syntax or IR changes.
