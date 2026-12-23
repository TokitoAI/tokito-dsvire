#!/usr/bin/env bash
# Independent image reproducibility check.
#
# Ported from .github/workflows/image-reproducibility.yml (workflow_dispatch +
# weekly cron). Start a build with TASK=image-reproducibility, or schedule
# that env on the existing tokito-dsvire pipeline (`17 3 * * 1` UTC).
#
# GitHub's actions/attest-build-provenance step has no Buildkite equivalent
# on this agent. The JSON evidence and inventory are still produced and
# uploaded; attestation is a documented gap.
set -euo pipefail
# shellcheck source=.buildkite/steps/ci-common.sh
source "$(dirname "$0")/ci-common.sh"

require_uv_version
require_docker
checkout_root

suffix="${BUILDKITE_BUILD_ID:-local}-$$"
commit="$(source_commit)"
image_a="dsvire-repro-a:${suffix}"
image_b="dsvire-repro-b:${suffix}"
container_a="dsvire-repro-a-${suffix}"
container_b="dsvire-repro-b-${suffix}"

cleanup() {
  upload_ci_out_evidence
  docker rm -f "$container_a" "$container_b" >/dev/null 2>&1 || true
  docker image rm "$image_a" "$image_b" >/dev/null 2>&1 || true
  rm -f dsvire-rootfs-a.tar dsvire-rootfs-b.tar
  rm -rf "$CI_SCRATCH"
}
trap cleanup EXIT

mkdir -p ci-out

echo "--- :snake: installing frozen test runtime"
uv sync --locked --extra test --extra visual

echo "--- :whale: building the production image twice without cache"
docker build --pull --no-cache -t "$image_a" .
docker build --pull --no-cache -t "$image_b" .

echo "--- :mag: comparing independent root filesystems"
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

echo "--- :package: publishing independent builder evidence"
upload_artifact ci-out/image-reproducibility.json
upload_artifact ci-out/image-rootfs-inventory.json
