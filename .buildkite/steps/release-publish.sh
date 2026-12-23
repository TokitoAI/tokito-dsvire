#!/usr/bin/env bash
# Build the release image, push it to GHCR, and cut the GitHub Release.
#
# Ported from the retired `.github/workflows/release.yml` `image` and
# `github-release` jobs. Pattern follows TokitoAI/tokito-mcp
# `.buildkite/steps/release-publish.sh`.
#
# Two credentials, same split as tokito-api:
#   * GHCR push uses a classic PAT from tokito-ghcr-token (App tokens cannot
#     push to GHCR).
#   * Creating the release uses a one-hour GitHub App installation token from
#     tokito-gh-token. The token is minted again immediately before the `gh`
#     release calls.
# Secrets never appear in argv or logs.
#
# Image provenance and SBOM are BuildKit attestations (`--provenance --sbom`)
# and need no GitHub OIDC. SHA256SUMS on the release is a self-consistency
# check of the downloaded files, not proof that the release was untampered.
#
# A retry must not rebuild. If `${REPO_IMAGE}:${version}` already exists, this
# script skips the build and the push rather than publishing a new digest over
# the tag.
set -euo pipefail
# shellcheck source=.buildkite/steps/ci-common.sh
source "$(dirname "$0")/ci-common.sh"

: "${BUILDKITE_TAG:?this step only runs on a tag build}"

require_docker
if ! docker buildx version >/dev/null 2>&1; then
  echo "docker buildx is required to publish provenance and SBOM attestations" >&2
  exit 1
fi
checkout_root

REPO_IMAGE="ghcr.io/tokitoai/tokito-dsvire"
REPO_GH="TokitoAI/tokito-dsvire"
version="$BUILDKITE_TAG"

if [[ ! "$version" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "refusing to publish a tag that is not vMAJOR.MINOR.PATCH: $version" >&2
  exit 1
fi

if [ ! -x /usr/local/bin/tokito-gh-token ] || [ ! -x /usr/local/bin/tokito-ghcr-token ]; then
  echo "release token helpers are missing on this agent (/usr/local/bin/tokito-gh-token and tokito-ghcr-token)" >&2
  exit 1
fi

mint_gh_token() {
  GH_TOKEN="$(/usr/local/bin/tokito-gh-token)"
  export GH_TOKEN
}

BUILDX_BUILDER=""
cleanup() {
  docker logout ghcr.io >/dev/null 2>&1 || true
  if [ -n "$BUILDX_BUILDER" ]; then
    docker buildx rm "$BUILDX_BUILDER" >/dev/null 2>&1 || true
  fi
  rm -rf "$CI_SCRATCH"
}
trap cleanup EXIT

echo "--- :docker: login to ghcr.io"
GHCR_TOKEN="$(/usr/local/bin/tokito-ghcr-token)"
printf '%s' "$GHCR_TOKEN" | docker login ghcr.io -u x-access-token --password-stdin
unset GHCR_TOKEN

inspect_err=""
reuse_published=0
if inspect_err="$(docker manifest inspect "${REPO_IMAGE}:${version}" 2>&1 >/dev/null)"; then
  echo "--- ${REPO_IMAGE}:${version} already exists; skipping rebuild and push"
  reuse_published=1
elif ! grep -qiE 'manifest unknown|name unknown|no such manifest|not found' <<<"$inspect_err"; then
  echo "could not inspect ${REPO_IMAGE}:${version}: ${inspect_err}" >&2
  exit 1
fi

mkdir -p ci-out
if command -v buildkite-agent >/dev/null 2>&1; then
  buildkite-agent artifact download "ci-out/release-verification.json" .
  buildkite-agent artifact download "ci-out/identity-eval.json" .
fi
if [ ! -f ci-out/release-verification.json ]; then
  echo "missing release-verification.json; refusing to publish without release verification evidence" >&2
  exit 1
fi
if [ ! -f ci-out/identity-eval.json ]; then
  echo "missing identity-eval.json; refusing to publish without identity evaluation evidence" >&2
  exit 1
fi

if [ "$reuse_published" != 1 ]; then
  # The default docker driver cannot attach SBOM/provenance. A docker-container
  # builder can, and needs no GitHub OIDC.
  BUILDX_BUILDER="tokito-dsvire-release-${BUILDKITE_BUILD_NUMBER:-local}-${BUILDKITE_RETRY_COUNT:-0}"
  docker buildx rm "$BUILDX_BUILDER" >/dev/null 2>&1 || true
  # Do not pass --use: that would change the shared agent's default builder,
  # and a concurrent plain `docker build` would then run in docker-container
  # and never load its image. The build already names --builder.
  docker buildx create --name "$BUILDX_BUILDER" --driver docker-container >/dev/null

  echo "--- :whale: push ${REPO_IMAGE}:${version} with provenance and SBOM"
  docker buildx build \
    --builder "$BUILDX_BUILDER" \
    --pull \
    --provenance=true \
    --sbom=true \
    --push \
    --label "org.opencontainers.image.source=https://github.com/${REPO_GH}" \
    --label "org.opencontainers.image.revision=${BUILDKITE_COMMIT:-}" \
    --label "org.opencontainers.image.version=${version}" \
    --tag "${REPO_IMAGE}:${version}" \
    .
fi

digest="$(docker buildx imagetools inspect "${REPO_IMAGE}:${version}" --format '{{.Manifest.Digest}}')"
printf '%s\n' "${REPO_IMAGE}:${version}@${digest}" > ci-out/image-digest.txt

echo "--- :lock: hashing release assets"
(
  cd ci-out
  sha256sum image-digest.txt release-verification.json identity-eval.json > SHA256SUMS
)

echo "--- :github: create the GitHub Release"
# Re-mint: the App token lasts one hour.
mint_gh_token
if gh release view "$version" --repo "$REPO_GH" >/dev/null 2>&1; then
  is_draft="$(gh release view "$version" --repo "$REPO_GH" --json isDraft --jq .isDraft)"
  if [ "$is_draft" != "true" ]; then
    echo "release $version is already published; skipping asset upload and draft edit"
    echo "--- ${version} already published"
    exit 0
  fi
  echo "release $version exists as a draft, uploading assets"
else
  gh release create "$version" \
    --repo "$REPO_GH" \
    --title "$version" \
    --generate-notes \
    --verify-tag \
    --draft
fi

gh release upload "$version" \
  ci-out/image-digest.txt \
  ci-out/SHA256SUMS \
  ci-out/release-verification.json \
  ci-out/identity-eval.json \
  --repo "$REPO_GH" \
  --clobber

gh release edit "$version" --repo "$REPO_GH" --draft=false

echo "--- ${version} published"
