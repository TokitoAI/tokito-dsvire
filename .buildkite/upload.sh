#!/usr/bin/env bash
# Bootstrap step: hand the right pipeline to Buildkite.
#
# A committed script rather than an inline `buildkite-agent pipeline upload`,
# because the agents run with no-command-eval=true and refuse anything that
# is not a path in the checkout.
#
# Dispatch rules:
#   1. If TASK is set, this is a manual or scheduled run (Buildkite has no
#      workflow_dispatch). Validate TASK loudly and upload ONLY that task's
#      committed pipeline file — never CI or release.
#   2. Otherwise, upload .buildkite/pipeline.yml (CI), and if BUILDKITE_TAG
#      is set, also upload .buildkite/release.yml. Keeping the tag decision
#      in bash instead of YAML `if: build.tag != null` makes it printable
#      and debuggable (same pattern as tokito-api and tokito-site).
set -euo pipefail

# Check the tag before any pipeline upload. A bad tag must not start CI and
# then fail, which would leave a green-looking CI upload with no release.
if [ -n "${BUILDKITE_TAG:-}" ] && [[ ! "${BUILDKITE_TAG}" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "BUILDKITE_TAG='${BUILDKITE_TAG}' is not vMAJOR.MINOR.PATCH; refusing to upload any pipeline" >&2
  exit 1
fi

if [ -n "${TASK:-}" ]; then
  case "${TASK}" in
    openclip-query)
      buildkite-agent pipeline upload .buildkite/benchmark-openclip-query.yml
      ;;
    query-ranking)
      buildkite-agent pipeline upload .buildkite/benchmark-query-ranking.yml
      ;;
    visual-benchmark)
      case "${ADAPTER:-}" in
        text-layout|rapidocr|openclip) ;;
        "")
          echo "ADAPTER is not set for TASK=visual-benchmark. Set ADAPTER to one of: text-layout, rapidocr, openclip" >&2
          exit 1
          ;;
        *)
          echo "ADAPTER='${ADAPTER}' is not one of: text-layout, rapidocr, openclip" >&2
          exit 1
          ;;
      esac
      buildkite-agent pipeline upload .buildkite/benchmark-visual.yml
      ;;
    image-reproducibility)
      buildkite-agent pipeline upload .buildkite/image-reproducibility.yml
      ;;
    *)
      echo "TASK='${TASK}' is not one of: openclip-query, query-ranking, visual-benchmark, image-reproducibility" >&2
      exit 1
      ;;
  esac
  exit 0
fi

buildkite-agent pipeline upload .buildkite/pipeline.yml

if [ -n "${BUILDKITE_TAG:-}" ]; then
  echo "--- :label: BUILDKITE_TAG=${BUILDKITE_TAG} — uploading release pipeline"
  buildkite-agent pipeline upload .buildkite/release.yml

  # Best-effort. An annotation failing here is a cosmetic loss, not a reason
  # to fail a build that otherwise correctly uploaded the release pipeline.
  buildkite-agent annotate --style info --context "release-decision" <<EOF || true
**Tag build: \`${BUILDKITE_TAG}\`.** Release pipeline uploaded. Publication is
explicitly gated on required CI and release verification (hash-pinned real-PDF
identity gate and release-ready runtime license audit).
EOF
else
  echo "--- :label: no tag on this build — CI only"

  buildkite-agent annotate --style info --context "release-decision" <<EOF || true
No tag on this build (\`BUILDKITE_TAG\` unset). CI only — no release pipeline
was uploaded, nothing will publish.
EOF
fi
