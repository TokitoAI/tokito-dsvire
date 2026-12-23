#!/usr/bin/env bash
# Shared setup for DS-ViRe CI, release, visual-benchmark, and image-
# reproducibility steps. Sourced, never executed.
#
# Benchmarks keep using common.sh: that file also requires the host-local
# corpus and creates BENCHMARK_SCRATCH. CI does not need those assets.
#
#   ${GITHUB_SHA}        -> $BUILDKITE_COMMIT
#   $RUNNER_TEMP         -> mktemp'd $CI_SCRATCH
#   setup-uv 0.12.3      -> require_uv_version (same pin as common.sh)
#
# shellcheck shell=bash

set -euo pipefail

require_uv_version() {
  local want="0.12.3" got
  if ! command -v uv >/dev/null 2>&1; then
    echo "uv is not on PATH; the build agent must provision uv ${want}" >&2
    exit 1
  fi
  got="$(uv --version | awk '{print $2}')"
  if [ "$got" != "$want" ]; then
    echo "uv ${got} is on PATH, need exactly ${want} (the version astral-sh/setup-uv pinned)" >&2
    exit 1
  fi
}

require_docker() {
  if ! command -v docker >/dev/null 2>&1; then
    echo "docker is not on PATH; this step builds and runs the production image" >&2
    exit 1
  fi
}

checkout_root() {
  if [ -n "${BUILDKITE_BUILD_CHECKOUT_PATH:-}" ]; then
    cd "$BUILDKITE_BUILD_CHECKOUT_PATH"
  else
    cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
  fi
}

source_commit() {
  if [ -n "${BUILDKITE_COMMIT:-}" ]; then
    printf '%s\n' "$BUILDKITE_COMMIT"
  else
    git rev-parse HEAD
  fi
}

build_suffix() {
  printf '%s\n' "${BUILDKITE_BUILD_NUMBER:-local}"
}

# Persistent under the agent's home, replacing setup-uv enable-cache.
UV_CACHE_DIR="${UV_CACHE_DIR:-$HOME/.cache/tokito-dsvire-ci-uv}"
mkdir -p "$UV_CACHE_DIR"
export UV_CACHE_DIR

CI_SCRATCH="$(mktemp -d "${TMPDIR:-/tmp}/dsvire-ci.XXXXXX")"
export CI_SCRATCH

upload_artifact() {
  local path="$1"
  if [ ! -f "$path" ]; then
    echo "missing artifact: $path" >&2
    return 1
  fi
  if command -v buildkite-agent >/dev/null 2>&1; then
    buildkite-agent artifact upload "$path"
  else
    echo "buildkite-agent not on PATH; leaving $path on disk"
  fi
}

upload_artifact_if_present() {
  local path="$1"
  if [ -f "$path" ]; then
    upload_artifact "$path"
  fi
}

# Upload whatever evidence landed in ci-out/, including after a failed gate.
# Missing files are skipped so a trap can run on both success and failure.
upload_ci_out_evidence() {
  local path
  [ -d ci-out ] || return 0
  shopt -s nullglob
  for path in ci-out/*.json ci-out/*.json.sha256 ci-out/*.txt ci-out/SHA256SUMS; do
    upload_artifact_if_present "$path" || true
  done
  shopt -u nullglob
}
