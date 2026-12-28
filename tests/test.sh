#!/usr/bin/env bash
# Harbor verification entry point for SecureShop (#17192 / #08179).
# Runs the independent verifier (71 checks) against the candidate workspace.
# Default target: /workspace (Harbor agent workspace). Exit code 0 = PASS (71/71), 1 = FAIL.
# NOTE: not executed on the authoring host (no bash/docker toolchain used there); syntax-checked with bash -n.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PKG_ROOT="$(cd "$HERE/.." && pwd)"
TARGET="${TARGET:-/workspace}"
OUT="${OUT:-/tmp/secureshop-verifier-report.json}"

export PYTHONUTF8=1
export SECURESHOP_PG_HOST="${SECURESHOP_PG_HOST:-127.0.0.1}"
export SECURESHOP_PG_PORT="${SECURESHOP_PG_PORT:-5432}"
export SECURESHOP_PG_USER="${SECURESHOP_PG_USER:-postgres}"
export SECURESHOP_PG_LOG="${SECURESHOP_PG_LOG:-/var/log/postgresql/postgresql.log}"

python -X utf8 "$PKG_ROOT/verifier/run_verifier.py" --target "$TARGET" --out "$OUT"
echo "verifier report: $OUT"
