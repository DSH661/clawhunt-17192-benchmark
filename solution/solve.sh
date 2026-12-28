#!/usr/bin/env bash
# Harbor reference-solution entry point for SecureShop (#17192 / #08179).
# Applies solution/reference-solution.patch to the task workspace.
# NOTE: not executed on the authoring host (no bash/docker toolchain used there); syntax-checked with bash -n.
# Native verified alternative: copy solution/reference/ over the workspace (see task/docs/repro.md).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PKG_ROOT="$(cd "$HERE/.." && pwd)"
TARGET="${TARGET:-/workspace}"
PATCH="$HERE/reference-solution.patch"

if [ ! -f "$PATCH" ]; then
  echo "missing patch: $PATCH" >&2
  exit 1
fi

cd "$TARGET"
if [ -d .git ]; then
  git apply --whitespace=nowarn "$PATCH"
elif command -v git >/dev/null 2>&1; then
  git apply --unsafe-paths --directory=. --whitespace=nowarn "$PATCH" 2>/dev/null || patch -p1 --batch < "$PATCH"
else
  patch -p1 --batch < "$PATCH"
fi

export SECURESHOP_DEBUG="${SECURESHOP_DEBUG:-0}"
python -X utf8 manage.py migrate --noinput
echo "SecureShop reference solution applied to $TARGET"
