# OBSTACLE Installation Guide (`INSTALLATION.md`)

This document provides reproducible installation instructions for **OBSTACLE Generation 1** (`obstacle-lang` v0.1.0) across Linux, macOS, and isolated CI/container environments.

---

## 1. System Requirements

- **Operating System**: Linux (x86_64 / ARM64), macOS (12+), or WSL2.
- **Python**: Python `3.10`, `3.11`, or `3.12` (standard library only; zero mandatory third-party packages required for the core compiler and OBIR Virtual Machine).

---

## 2. Method A: Clean Installation Script (Recommended — Zero External Dependencies)

The repository includes a self-contained installation script (`scripts/install.sh`) powered by `Obstacle/install_obstacle.py`. It works in both standard development environments and minimal containers without `pip` or `setuptools`.

```bash
# Install into ~/.local (creates ~/.local/bin/obs and ~/.local/lib/obstacle_lang)
# and generate release distributions in dist/releases/
bash scripts/install.sh
```

### Custom Prefix Installation (Fresh Environment Verification)

To install into an isolated directory (for example `/tmp/obs-clean-env`) and verify that `obs` runs with zero reliance on the repository or `PYTHONPATH`:

```bash
bash scripts/install.sh --prefix /tmp/obs-clean-env

# Run from outside the repository with empty PYTHONPATH
cd /tmp
PYTHONPATH="" /tmp/obs-clean-env/bin/obs --version
```

Expected output:

```text
OBSTACLE (obs) v0.1.0 — Generation 1 OBIR Virtual Machine
```

---

## 3. Method B: Standard `pip` / Virtual Environment Installation

In environments where `pip` and `setuptools>=68.0` are installed:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip setuptools wheel

# Install obstacle-lang v0.1.0
pip install ./Obstacle

# Optionally install pinned test/numerical extras from requirements.txt
pip install -r Obstacle/requirements.txt
```

Verify the installed entry point:

```bash
which obs
obs --version
obs test
```

---

## 4. Method C: Installing from Built Release Artifacts (`dist/releases/`)

Running `bash scripts/install.sh` (or `python3 Obstacle/install_obstacle.py --build-artifacts dist/releases --artifacts-only`) produces two redistributable packages in `dist/releases/`:

1. `dist/releases/obstacle_lang-0.1.0-py3-none-any.whl` (PEP 427 Wheel)
2. `dist/releases/obstacle-lang-0.1.0.tar.gz` (Source Distribution)

You can install directly from the wheel on any machine with `pip`:

```bash
pip install dist/releases/obstacle_lang-0.1.0-py3-none-any.whl
```

---

## 5. Post-Installation Verification

Run the built-in compiler and OBIR verification suite:

```bash
obs test
```

Test end-to-end compilation and OBIR execution:

```bash
obs check Obstacle/examples/hello.obs
obs build Obstacle/examples/hello.obs -o /tmp/hello.obir
obs run /tmp/hello.obir
```
