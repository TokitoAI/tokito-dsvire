#!/usr/bin/env bash
# Run from the checkout root. Use an isolated scratch repository for realistic
# base-to-HEAD diffs including deletes, renames and mixed changes.
set -euo pipefail
script=$PWD/.github/ci-scope.sh
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
git init -q
git config user.name Test
git config user.email test@example.invalid
commit() { git add -A; git commit -qm test; }
check() {
  local actual
  actual=$(bash "$script" "$1")
  [[ "$actual" == "$(printf 'site=%s\nservice=%s' "$2" "$3")" ]] || { echo "Wrong scope: $actual"; exit 1; }
}
mkdir -p website src .github/workflows
touch src/main.py
commit
base=$(git rev-parse HEAD)
check missing true true
touch website/index.html
commit
check "$base" true false
touch requirements.lock
commit
check "$(git rev-parse HEAD^)" false true
check "$base" true true
git mv src/main.py website/moved.py
commit
check "$(git rev-parse HEAD^)" true true
touch .github/workflows/ci.yml
commit
check "$(git rev-parse HEAD^)" true true
