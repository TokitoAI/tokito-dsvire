#!/usr/bin/env bash
# Buildkite port of .github/workflows/ci.yml's `test` job.
#
# One job, same gates, in the same order: frozen visual runtime, model-boundary
# tests, ColSmol lock audit, release verification, hybrid-query / hostile-PDF /
# service-load evidence, two no-cache production image builds, rootfs compare,
# then the container robustness, license, unsafe-config, and health smokes.
set -euo pipefail
# shellcheck source=.buildkite/steps/ci-common.sh
source "$(dirname "$0")/ci-common.sh"

require_uv_version
require_docker
checkout_root

suffix="$(build_suffix)"
commit="$(source_commit)"
image_a="tokito-dsvire:repro-a-${suffix}"
image_b="tokito-dsvire:repro-b-${suffix}"
image_ci="tokito-dsvire:ci-${suffix}"
container_a="dsvire-repro-a-${suffix}"
container_b="dsvire-repro-b-${suffix}"
container_ci="dsvire-ci-${suffix}"
token="ci-service-token-that-is-at-least-32-bytes"

cleanup() {
  upload_ci_out_evidence
  docker rm -f "$container_ci" "$container_a" "$container_b" >/dev/null 2>&1 || true
  docker image rm "$image_a" "$image_b" "$image_ci" >/dev/null 2>&1 || true
  rm -rf "$CI_SCRATCH"
  rm -f dsvire-rootfs-a.tar dsvire-rootfs-b.tar
}
trap cleanup EXIT

mkdir -p ci-out

echo "--- :snake: installing frozen test and visual runtime"
uv sync --locked --extra test --extra visual

echo "--- :mag: validating pinned model boundary without downloading weights"
uv run --frozen --no-sync pytest -q \
  tests/test_model_manifest.py tests/test_acquire_model.py \
  tests/test_colsmol_encoder.py tests/test_hybrid_query.py

echo "--- :closed_lock_with_key: auditing frozen ColSmol indexing profile"
# CVE-2026-137940 (Pillow 13.0.0) has no fixed PyPI release yet (13.1.0 scheduled
# 2027-01-02); recheck after 2027-01-03 once Pillow publishes the patch.
uv run --frozen --no-sync pip-audit \
  --requirement requirements/colsmol.lock \
  --no-deps --disable-pip --strict \
  --ignore-vuln PYSEC-2026-3804 \
  --ignore-vuln PYSEC-2026-3929 \
  --ignore-vuln CVE-2026-137940

echo "--- :white_check_mark: running release-wide verification"
uv run --frozen --no-sync python scripts/verify_release.py \
  --json-out ci-out/release-verification.json
upload_artifact ci-out/release-verification.json

echo "--- :bar_chart: exact-registry hybrid query core benchmark"
uv run --frozen --no-sync python scripts/benchmark_hybrid_query_core.py \
  --json-out ci-out/hybrid-query-core-evidence.json
upload_artifact ci-out/hybrid-query-core-evidence.json

echo "--- :page_facing_up: exporting hostile PDF evidence"
uv run --frozen --no-sync python scripts/evaluate_hostile_pdfs.py \
  --json-out ci-out/hostile-pdf-evidence.json
upload_artifact ci-out/hostile-pdf-evidence.json

echo "--- :zap: production-boundary load evidence"
uv run --frozen --no-sync python scripts/evaluate_service_load.py \
  --cold-requests 2 --warm-requests 4 --overload-requests 6 \
  --source-commit "$commit" \
  --json-out ci-out/service-load-evidence.json
upload_artifact ci-out/service-load-evidence.json

echo "--- :whale: building the production image twice without cache"
docker build --pull --no-cache -t "$image_a" .
docker build --pull --no-cache -t "$image_b" .
docker tag "$image_a" "$image_ci"

echo "--- :mag: comparing independent production image root filesystems"
docker create --name "$container_a" "$image_a"
docker create --name "$container_b" "$image_b"
docker export --output dsvire-rootfs-a.tar "$container_a"
docker export --output dsvire-rootfs-b.tar "$container_b"
first_id=$(docker image inspect --format '{{.Id}}' "$image_a")
second_id=$(docker image inspect --format '{{.Id}}' "$image_b")
base_image=$(head -n 1 Dockerfile | sed 's/^FROM //')
uv run --frozen --no-sync python scripts/compare_image_rootfs.py \
  dsvire-rootfs-a.tar dsvire-rootfs-b.tar \
  --source-commit "$commit" --base-image "$base_image" \
  --first-image-id "$first_id" --second-image-id "$second_id" \
  --json-out ci-out/image-reproducibility.json \
  --inventory-out ci-out/image-rootfs-inventory.json
upload_artifact ci-out/image-reproducibility.json
upload_artifact ci-out/image-rootfs-inventory.json

echo "--- :package: container robustness corpus"
docker run --rm --entrypoint python "$image_ci" \
  scripts/evaluate_robustness.py

echo "--- :balance_scale: container runtime license audit"
docker run --rm --entrypoint python "$image_ci" \
  scripts/audit_runtime_licenses.py

echo "--- :no_entry: container refuses unsafe production configuration"
if docker run --rm "$image_ci"; then
  echo "container unexpectedly started without DSVIRE_SERVICE_TOKEN" >&2
  exit 1
fi

echo "--- :stethoscope: container health smoke"
docker run -d --name "$container_ci" \
  -e DSVIRE_SERVICE_TOKEN="$token" \
  -p 127.0.0.1::8081 "$image_ci"
port=$(docker port "$container_ci" 8081/tcp | sed 's/.*://')
ready=""
for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${port}/v1/ready"; then
    status=$(curl -sS -o /dev/null -w '%{http_code}' \
      -X POST -H 'content-type: application/pdf' \
      "http://127.0.0.1:${port}/v1/evidence/symbol?manufacturer=Acme&mpn=A1&package=SOIC-8")
    test "$status" = 401
    authenticated_status=$(curl -sS -o /dev/null -w '%{http_code}' \
      -X POST -H 'content-type: application/pdf' \
      -H "authorization: Bearer $token" \
      --data-binary '%PDF-fake' \
      "http://127.0.0.1:${port}/v1/evidence/symbol?manufacturer=Acme&mpn=A1&package=SOIC-8")
    test "$authenticated_status" = 422
    ready=1
    break
  fi
  sleep 1
done
if [ -z "$ready" ]; then
  docker logs "$container_ci" >&2 || true
  echo "container did not become ready" >&2
  exit 1
fi
