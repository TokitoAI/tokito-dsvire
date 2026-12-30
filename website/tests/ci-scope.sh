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
  [[ "$actual" == "$(printf 'site=%s\nservice=%s\nci=%s' "$2" "$3" "${4:-false}")" ]] || { echo "Wrong scope: $actual"; exit 1; }
}
mkdir -p website src .github/workflows
printf 'jobs:\n  test:\n    runs-on: ubuntu-latest\n    steps: []\n' >.github/workflows/ci.yml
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
cat >.github/workflows/ci.yml <<'YAML'
jobs:
  qualification:
    needs: scope
    if: needs.scope.outputs.service == 'true'
    runs-on: ubuntu-latest
    steps: []
YAML
commit
check "$(git rev-parse HEAD^)" true false true
check "$base" true true true
sed -i 's/ubuntu-latest/ubuntu-24.04/' .github/workflows/ci.yml
commit
check "$(git rev-parse HEAD^)" true true true
cat >.github/workflows/ci.yml <<'YAML'
jobs:
  qualification:
    steps:
      - run: echo old
    runs-on: ubuntu-latest
YAML
commit
sed -i 's/echo old/echo new/' .github/workflows/ci.yml
commit
check "$(git rev-parse HEAD^)" true true true
git reset -q --hard "$base"
mkdir -p website
touch website/index.html
commit
for path in .github/ci-scope.sh .buildkite/upload.sh; do
  mkdir -p "$(dirname "$path")"
  touch "$path"
  commit
  check "$base" true false true
  git reset -q --hard HEAD^
done

# Exercise dispatch without a real agent or access to any benchmark data.
cd "$(dirname "$script")/.."
export PATH="$tmp:$PATH"
printf '%s\n' '#!/bin/sh' 'echo "$*" > "$DISPATCH"' >"$tmp/buildkite-agent"
chmod +x "$tmp/buildkite-agent"
export DISPATCH="$tmp/dispatch" BUILDKITE_PULL_REQUEST=123
BUILDKITE_SOURCE=webhook TASK=query-ranking bash .buildkite/upload.sh >/dev/null
[[ ! -e "$DISPATCH" ]]
for task in '' unknown; do
  if BUILDKITE_SOURCE=ui TASK="$task" bash .buildkite/upload.sh 2>/dev/null; then exit 1; fi
done
for task in openclip-query query-ranking; do
  BUILDKITE_SOURCE=ui TASK="$task" bash .buildkite/upload.sh
  [[ $(cat "$DISPATCH") == "pipeline upload .buildkite/benchmark-$task.yml" ]]
done
