# OBSTACLE Source Formatter Guide (`FORMATTER_GUIDE.md`)

The **OBSTACLE Formatter** (`Obstacle/compiler/formatter/formatter.py`, invoked via `obs fmt`) is an AST-backed canonical code formatter that enforces consistent 4-space indentation, operator spacing, blank-line grouping, and comment preservation with **zero semantic changes**.

---

## 1. CLI Usage

### Format Files In-Place

```bash
obs fmt program.obs
obs fmt Obstacle/examples/
```

### Check Formatting in CI (`--check`)

Exits with status code `0` if all target files are already canonically formatted, or status code `1` if any file requires formatting:

```bash
obs fmt --check Obstacle/examples/multifile/main_project.obs
```

### Format to Standard Output (`--stdout`) or via Standard Input (`--stdin`)

```bash
# Print formatted code to stdout without modifying the file
obs fmt --stdout program.obs

# Pipe source code through stdin (used by editor integrations)
cat program.obs | obs fmt --stdin
```

---

## 2. Canonical Formatting Rules

1. **4-Space Indentation**: Every block level (`type`, `fn`, `if`, `elif`, `else`, `for`, `while`) is indented by exactly 4 spaces.
2. **Module & Import Header Grouping**:
   - `module <Name>` appears first, followed by a single blank line.
   - `import <module>` declarations appear next, followed by a single blank line before top-level types, functions, or statements.
3. **Top-Level Declaration Spacing**: Top-level `type` and `fn` blocks are separated by a single blank line. Multiple consecutive blank lines are collapsed to at most one blank line.
4. **Canonical Operator & Punctuation Spacing**:
   - Binary operators (`+`, `-`, `*`, `/`, `%`, `@`, `==`, `!=`, `<`, `<=`, `>`, `>=`, `and`, `or`) and assignment operators (`=`, `+=`, `-=`, `*=`, `/=`) are surrounded by single spaces.
   - Type annotations use `<name>: <Type>` and function return signatures use `-> <ReturnType>:`.
5. **Precedence-Preserving Parentheses**: Sub-expressions with lower operator precedence than their parent expression (e.g., `(a + b) * 2`) retain parentheses automatically.
6. **Comment Preservation**: Both standalone `# ...` comments and inline trailing `# ...` comments are preserved.
7. **Automatic Semantic Invariance Verification**: After formatting, `ObstacleFormatter` re-parses the formatted output and lowers both the original AST and formatted AST to OBIR to verify that the instruction streams are identical.

---

## 3. Verifying the Formatter

```bash
PYTHONPATH=Obstacle python3 -m unittest Obstacle/tests/test_formatter.py -v
```
