#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"
LOG_DIR="${REPO_DIR}/logs"

mkdir -p "${LOG_DIR}"

streams=(ibera1 ibera2 ibera3 ibera4)

for stream in "${streams[@]}"; do
    log_file="${LOG_DIR}/${stream}.log"
    echo "==> Ejecutando ${stream}"
    "${PYTHON_BIN}" "${REPO_DIR}/scripts/std_calc_ccma.py" --preset "${stream}" "$@" \
        > "${log_file}" 2>&1
done
