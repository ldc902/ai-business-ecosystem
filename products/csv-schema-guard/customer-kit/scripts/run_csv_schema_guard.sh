#!/usr/bin/env bash
# Exit codes: 0 = no material drift, 1 = drift, 2 = input/configuration error.
set -u
if [ "$#" -ne 3 ]; then
  echo "Usage: bash run_csv_schema_guard.sh INPUT.csv BASELINE.json REPORT_DIRECTORY" >&2
  exit 2
fi
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CLI="$ROOT/.venv/bin/csv-schema-guard"
if [ ! -x "$CLI" ]; then
  echo "Local .venv CLI not found. Run scripts/install_posix.sh first." >&2
  exit 2
fi
input_csv="$1"
baseline_json="$2"
report_directory="$3"
mkdir -p "$report_directory" || exit 2
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
report_path="${report_directory%/}/schema-drift-${timestamp}-$$.json"
"$CLI" compare "$input_csv" --baseline "$baseline_json" --report "$report_path"
exit "$?"
