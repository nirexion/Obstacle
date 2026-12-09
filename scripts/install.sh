#!/usr/bin/env bash
# OBSTACLE Generation 1 (v0.1.0) Reproducible Setup & Installation Script
# Supports Linux and macOS environments with Python >= 3.10.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
OBSTACLE_DIR="${REPO_ROOT}/Obstacle"

PREFIX="${OBSTACLE_PREFIX:-$HOME/.local}"
BUILD_ARTIFACTS="${OBSTACLE_BUILD_ARTIFACTS:-${REPO_ROOT}/dist/releases}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --prefix)
      PREFIX="$2"
      shift 2
      ;;
    --artifacts-dir)
      BUILD_ARTIFACTS="$2"
      shift 2
      ;;
    *)
      echo "Unknown option: $1" >&2
      echo "Usage: $0 [--prefix <DIR>] [--artifacts-dir <DIR>]" >&2
      exit 1
      ;;
  esac
done

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is required to install obstacle-lang." >&2
  exit 1
fi

PY_VERSION="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
echo "==> Detected Python ${PY_VERSION}"

# Install via self-contained installer (works with or without pip/setuptools)
python3 "${OBSTACLE_DIR}/install_obstacle.py" \
  --prefix "${PREFIX}" \
  --build-artifacts "${BUILD_ARTIFACTS}"

# If PEP 517 `build` package is available, also run standard `python3 -m build`
if python3 -c "import build" >/dev/null 2>&1; then
  echo "==> Building standard PEP 517 sdist and wheel via python3 -m build..."
  python3 -m build --sdist --wheel --outdir "${BUILD_ARTIFACTS}" "${OBSTACLE_DIR}"
  if [[ -f "${BUILD_ARTIFACTS}/obstacle_lang-0.1.0.tar.gz" && ! -f "${BUILD_ARTIFACTS}/obstacle-lang-0.1.0.tar.gz" ]]; then
    cp "${BUILD_ARTIFACTS}/obstacle_lang-0.1.0.tar.gz" "${BUILD_ARTIFACTS}/obstacle-lang-0.1.0.tar.gz"
  fi
fi

test -f "${BUILD_ARTIFACTS}/obstacle-lang-0.1.0.tar.gz"
test -f "${BUILD_ARTIFACTS}/obstacle_lang-0.1.0-py3-none-any.whl"

echo "==> Verifying installed obs executable in isolated environment (PYTHONPATH='')..."
PYTHONPATH="" "${PREFIX}/bin/obs" --version
echo "==> Installation complete. Ensure ${PREFIX}/bin is on your PATH."

