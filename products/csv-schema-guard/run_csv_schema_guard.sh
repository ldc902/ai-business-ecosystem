#!/usr/bin/env bash
# Run one local CSV schema check and preserve the CLI's exit code.
# Exit codes: 0 = no material drift, 1 = drift found, 2 = input/configuration error.
set -u

if [ "$#" -ne 3 ]; then
  echo "Usage: bash run_csv_schema_guard.sh INPUT.csv BASELINE.json REPORT_DIRECTORY" >&2
  exit 2
fi

input_csv="$1"
baseline_json="$2"
report_directory="$3"

cli="${CSV_SCHEMA_GUARD_BIN:-csv-schema-guard}"
if [[ "$cli" == */* ]]; then
  if [ ! -x "$cli" ]; then
    echo "CSV_SCHEMA_GUARD_BIN is not an executable file." >&2
    exit 2
  fi
elif ! command -v "$cli" >/dev/null 2>&1; then
  echo "csv-schema-guard is not installed or is not available on PATH." >&2
  exit 2
fi

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
report_path="${report_directory%/}/schema-drift-${timestamp}-$$.json"

# Do not enable "set -e" here: exit code 1 is a valid drift finding and must
# be returned to cron/CI rather than being rewritten as a script failure.
"$cli" compare "$input_csv" --baseline "$baseline_json" --report "$report_path"
result=$?
exit "$result"
