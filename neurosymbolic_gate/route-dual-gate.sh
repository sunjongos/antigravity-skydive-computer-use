#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if command -v python3 >/dev/null 2>&1 && python3 -c "import sys" >/dev/null 2>&1; then
  PY_BIN="python3"
elif command -v python >/dev/null 2>&1 && python -c "import sys" >/dev/null 2>&1; then
  PY_BIN="python"
elif [ -x "/mnt/c/Users/sunjo/AppData/Local/Programs/Python/Python313/python.exe" ]; then
  PY_BIN="/mnt/c/Users/sunjo/AppData/Local/Programs/Python/Python313/python.exe"
else
  echo '{"error":"python runtime not found"}' >&2
  exit 127
fi

GATE_PY="${SCRIPT_DIR}/jev_gemini_decision_gate.py"
if [[ "${PY_BIN}" == *.exe ]] && command -v wslpath >/dev/null 2>&1; then
  GATE_PY="$(wslpath -w "${GATE_PY}")"
fi

if [ "$#" -eq 0 ]; then
  set -- doctor
fi

exec "${PY_BIN}" "${GATE_PY}" "$@"
