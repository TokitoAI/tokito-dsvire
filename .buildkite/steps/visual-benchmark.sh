#!/usr/bin/env bash
# Hash-pinned visual comparator benchmark.
#
# Ported from .github/workflows/visual-benchmark.yml (workflow_dispatch with
# adapter choice). Buildkite has no workflow_dispatch: start a build with
# TASK=visual-benchmark and ADAPTER=text-layout|rapidocr|openclip.
set -euo pipefail
# shellcheck source=.buildkite/steps/ci-common.sh
source "$(dirname "$0")/ci-common.sh"

require_uv_version
checkout_root

case "${ADAPTER:-}" in
  text-layout|rapidocr|openclip) ;;
  "")
    echo "ADAPTER is not set. Set ADAPTER to one of: text-layout, rapidocr, openclip" >&2
    exit 1
    ;;
  *)
    echo "ADAPTER='${ADAPTER}' is not one of: text-layout, rapidocr, openclip" >&2
    exit 1
    ;;
esac

cleanup() {
  upload_ci_out_evidence
  rm -rf "$CI_SCRATCH"
}
trap cleanup EXIT

echo "--- :mag: checking dependency lock"
uv run --no-project python scripts/check_dependency_lock.py

echo "--- :snake: installing frozen benchmark runtime"
extras=(--extra test --extra visual)
if [ "$ADAPTER" = openclip ]; then extras+=(--extra openclip); fi
uv sync --locked "${extras[@]}"

echo "--- :closed_lock_with_key: auditing resolved locked benchmark environment"
uv pip uninstall tokito-dsvire
uv run --frozen --no-sync pip-audit --local --strict
uv sync --locked "${extras[@]}"

echo "--- :eyes: running hash-pinned visual benchmark"
mkdir -p ci-out
commit="$(source_commit)"
result="ci-out/visual-benchmark-${ADAPTER}-${commit}.json"
uv run --frozen --no-sync python scripts/evaluate_visual.py \
  --cache-dir "$CI_SCRATCH/dsvire-visual-sources" \
  --adapter "$ADAPTER" \
  --json-out "$result"
(cd ci-out && sha256sum "$(basename "$result")" > "$(basename "$result").sha256")

[ -f "$result" ] || { echo "no benchmark evidence produced at $result" >&2; exit 1; }
[ -f "${result}.sha256" ] || { echo "no sha256 sidecar produced at ${result}.sha256" >&2; exit 1; }

echo "--- :package: publishing benchmark evidence only"
upload_artifact "$result"
upload_artifact "${result}.sha256"
