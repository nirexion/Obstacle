# OBSTACLE VS Code Extension Installation & Usage Guide (`VSCODE_EXTENSION_GUIDE.md`)

This guide covers installing, configuring, and using the **OBSTACLE Language Support** extension (`nirexion.obstacle-language`) in Visual Studio Code.

---

## 1. Extension Identity & Capabilities

| Property | Value |
| :--- | :--- |
| **Extension Name** | `OBSTACLE Language Support` |
| **Extension ID** | `nirexion.obstacle-language` |
| **Version** | `0.1.1` (Generation 1.1 Toolchain) |
| **Source Path** | `Obstacle/editors/vscode/` |
| **Supported Extensions** | `.obs` (OBSTACLE Source), `.obir` (OBIR Disassembly) |

### Included Features
- **Syntax Highlighting**: TextMate grammars for `.obs` (`syntaxes/obstacle.tmLanguage.json`) and `.obir` (`syntaxes/obir.tmLanguage.json`), highlighting comments (`#`), strings, escapes, module/import/function/type declarations, control flow keywords, mutability (`let`, `mut`), and primitive/collection types (`Int`, `Float64`, `Bool`, `String`, `Void`, `List`, `Tensor`).
- **Bracket Matching & Indentation**: Automatic indentation after colon-terminated headers (`fn`, `type`, `struct`, `if`, `elif`, `else`, `for`, `while`) and auto-outdent on `return`, `break`, and `continue`.
- **Code Snippets**: Built-in templates for `module`, `import`, `fn`, `type`, `let`, `mut`, `if`, `ifelse`, `for`, `while`, and `tensor`.
- **LSP Integration**: Connects directly to `obs lsp` over JSON-RPC stdio for real-time syntax and semantic diagnostics, context-aware autocomplete, hover documentation, go-to-definition, find references, document symbols, workspace symbols, and safe rename refactoring.
- **Integrated Terminal Commands**: Run, build, type-check, format, or debug the active `.obs` file directly from the editor title bar or command palette.

---

## 2. Prerequisites

Install the `obs` CLI (`obstacle-lang`) and ensure `~/.local/bin` is on your `PATH`:

```bash
bash scripts/install.sh
obs --version
```

---

## 3. Installing the VS Code Extension Locally

### Option A: Development Symlink Installation (Instant)

Link `Obstacle/editors/vscode` into your VS Code extensions directory:

```bash
mkdir -p ~/.vscode/extensions
ln -s "$(pwd)/Obstacle/editors/vscode" ~/.vscode/extensions/nirexion.obstacle-language-0.1.1
```

Reload VS Code (`Developer: Reload Window`) and open any `.obs` file.

### Option B: Packaging and Installing a `.vsix` Bundle

If you have Node.js and `@vscode/vsce` installed:

```bash
cd Obstacle/editors/vscode
npm install
npm run compile
npx --yes @vscode/vsce package -o obstacle-language-0.1.1.vsix
code --install-extension obstacle-language-0.1.1.vsix
```

---

## 4. Commands & Keybindings

| Command ID | Command Palette Title | Default Shortcut | CLI Equivalent |
| :--- | :--- | :--- | :--- |
| `obstacle.runCurrentFile` | `OBSTACLE: Run Current File (obs run)` | `Ctrl+Shift+R` (`Cmd+Shift+R`) | `obs run <file.obs>` |
| `obstacle.buildCurrentFile` | `OBSTACLE: Build Current File to OBIR (obs build)` | `Ctrl+Shift+B` (`Cmd+Shift+B`) | `obs build <file.obs>` |
| `obstacle.checkCurrentFile` | `OBSTACLE: Type-Check Current File (obs check)` | — | `obs check <file.obs>` |
| `obstacle.formatCurrentFile` | `OBSTACLE: Format Current File (obs fmt)` | `Shift+Alt+F` | `obs fmt <file.obs>` |
| `obstacle.debugCurrentFile` | `OBSTACLE: Debug Current File in OBIR Debugger (obs debug)` | — | `obs debug <file.obs>` |
| `obstacle.restartLanguageServer` | `OBSTACLE: Restart Language Server (obs lsp)` | — | `obs lsp` |

---

## 5. Extension Settings (`settings.json`)

```json
{
  "obstacle.executablePath": "obs",
  "obstacle.lsp.enable": true,
  "obstacle.formatOnSave": true
}
```
