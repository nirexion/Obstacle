# Contributing to OBSTACLE

## Engineering Principles

1. **No Fake Execution**: Never delegate `.obs` execution to Python's `eval()` or `exec()`. Every `.obs` program must traverse the OBSTACLE Lexer -> Parser -> AST -> Semantic Type Checker -> OBIR / Tree-Walk Runtime pipeline.
2. **Grammar-First Design**: Every new syntax construct must be added to `docs/grammar.ebnf` and `docs/language-spec.md` before implementation.
3. **Mandatory Automated Tests**: Every lexer rule, parser node, semantic check, and runtime behavior must have unit test coverage under `tests/` before a milestone is marked completed.
4. **Honest Status Reporting**: Never create empty placeholder modules or mark planned milestones as completed in `DEVELOPMENT_STATUS.md`.
