#!/usr/bin/env bash
# Release verification for a tag build.
#
# Ported from .github/workflows/release.yml's `verify` job: release-wide
# verification, release-ready runtime licenses, the hash-pinned real-PDF
# identity gate, then the production image robustness, license, and boundary
# smokes. Publication is a later step.
set -euo pipefail
# shellcheck source=.buildkite/steps/ci-common.sh
source "$(dirname "$0")/ci-common.sh"

: "${BUILDKITE_TAG:?this step only runs on a tag build}"

require_uv_version
require_docker
checkout_root

suffix="$(build_suffix)"
image="tokito-dsvire:release-check-${suffix}"
container="dsvire-release-check-${suffix}"
token="ci-service-token-that-is-at-least-32-bytes"

cleanup() {
  upload_ci_out_evidence
  docker rm -f "$container" >/dev/null 2>&1 || true
  docker image rm "$image" >/dev/null 2>&1 || true
  rm -rf "$CI_SCRATCH"
}
trap cleanup EXIT

mkdir -p ci-out

echo "--- :snake: installing frozen test and visual runtime"
uv sync --locked --extra test --extra visual

echo "--- :white_check_mark: running release-wide verification"
uv run --frozen --no-sync python scripts/verify_release.py \
  --json-out ci-out/release-verification.json
upload_artifact ci-out/release-verification.json

echo "--- :balance_scale: requiring production-ready runtime licenses"
uv run --frozen --no-sync python scripts/audit_runtime_licenses.py \
  --require-release-ready

echo "--- :page_facing_up: hash-pinned real-PDF identity gate"
uv run --frozen --no-sync python scripts/evaluate_identity.py \
  --cache-dir "$CI_SCRATCH/dsvire-eval" \
  --json-out ci-out/identity-eval.json
upload_artifact ci-out/identity-eval.json

echo "--- :whale: building the production image"
docker build --pull -t "$image" .

echo "--- :package: container robustness corpus"
docker run --rm --entrypoint python "$image" \
  scripts/evaluate_robustness.py

echo "--- :balance_scale: container runtime license audit"
docker run --rm --entrypoint python "$image" \
  scripts/audit_runtime_licenses.py --require-release-ready

echo "--- :stethoscope: container boundary smoke"
if docker run --rm "$image"; then
  echo "container unexpectedly started without DSVIRE_SERVICE_TOKEN" >&2
  exit 1
fi
docker run -d --name "$container" \
  -e DSVIRE_SERVICE_TOKEN="$token" \
  -p 127.0.0.1::8081 "$image"
port=$(docker port "$container" 8081/tcp | sed 's/.*://')
ready=""
for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${port}/v1/ready"; then
    status=$(curl -sS -o /dev/null -w '%{http_code}' \
      -X POST -H 'content-type: application/pdf' \
      -H "authorization: Bearer $token" \
      --data-binary '%PDF-fake' \
      "http://127.0.0.1:${port}/v1/evidence/symbol?manufacturer=Acme&mpn=A1&package=SOIC-8")
    test "$status" = 422
    ready=1
    break
  fi
  sleep 1
done
if [ -z "$ready" ]; then
  docker logs "$container" >&2 || true
  echo "container did not become ready" >&2
  exit 1
fi
