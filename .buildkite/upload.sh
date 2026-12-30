#!/usr/bin/env bash
# Webhooks validate the site even when the pipeline inherits a benchmark TASK.
# Only explicitly initiated builds may dispatch a benchmark.
set -euo pipefail
case "${BUILDKITE_SOURCE:-}" in
  ui|api) ;;
  *)
    out=$(mktemp -d)
    trap 'rm -rf "$out"' EXIT
    bash website/tests/package.sh "$out/site.tar.gz"
    tar -tzf "$out/site.tar.gz"
    exit 0
    ;;
esac

case "${TASK:-}" in
  openclip-query)
    buildkite-agent pipeline upload .buildkite/benchmark-openclip-query.yml
    ;;
  query-ranking)
    buildkite-agent pipeline upload .buildkite/benchmark-query-ranking.yml
    ;;
  "")
    echo "TASK is not set. Start this build with, for example:" >&2
    echo "  TASK=openclip-query" >&2
    echo "  TASK=query-ranking" >&2
    exit 1
    ;;
  *)
    echo "TASK='${TASK}' is not one of: openclip-query, query-ranking" >&2
    exit 1
    ;;
esac
