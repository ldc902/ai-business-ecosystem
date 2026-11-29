#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WHEEL="$(find "$ROOT/wheel" -maxdepth 1 -type f -name 'csv_schema_guard-0.1.0-*.whl' -print -quit)"
if [ -z "$WHEEL" ]; then
  echo "Bundled CSV Schema Guard wheel was not found." >&2
  exit 2
fi
python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 2)' || {
  echo "Python 3.11 or newer is required." >&2
  exit 2
}
python3 "$ROOT/scripts/verify_wheel.py" "$ROOT/BUILD_MANIFEST.txt" "$WHEEL"
python3 -m venv "$ROOT/.venv"
"$ROOT/.venv/bin/python" -m pip install --no-index "$WHEEL"
echo "Installed CSV Schema Guard into the local .venv."
