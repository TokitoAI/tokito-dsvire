#!/usr/bin/env bash
# Build the release image, push it to GHCR, and cut the GitHub Release.
#
# Ported from .github/workflows/release.yml's `image` and `github-release`
# jobs. Credentials follow tokito-api's release-publish.sh:
#   * GHCR push uses /usr/local/bin/tokito-ghcr-token (classic PAT; App
#     installation tokens cannot push container packages).
#   * Creating the release uses /usr/local/bin/tokito-gh-token (one-hour
#     GitHub App installation token).
# Tokens are never passed on argv and never printed.
set -euo pipefail
# shellcheck source=.buildkite/steps/ci-common.sh
source "$(dirname "$0")/ci-common.sh"

: "${BUILDKITE_TAG:?this step only runs on a tag build}"

require_docker
checkout_root

REPO_IMAGE="ghcr.io/tokitoai/tokito-dsvire"
REPO_GH="TokitoAI/tokito-dsvire"
version="$BUILDKITE_TAG"

case "$version" in
  v[0-9]*.[0-9]*.[0-9]*) ;;
  *) echo "refusing to publish a tag that is not vMAJOR.MINOR.PATCH: $version" >&2; exit 1 ;;
esac

if [ ! -x /usr/local/bin/tokito-gh-token ] || [ ! -x /usr/local/bin/tokito-ghcr-token ]; then
  echo "release token helpers are missing on this agent (/usr/local/bin/tokito-gh-token and tokito-ghcr-token)" >&2
  exit 1
fi

GH_TOKEN="$(/usr/local/bin/tokito-gh-token)"
export GH_TOKEN

GHCR_TOKEN="$(/usr/local/bin/tokito-ghcr-token)"

echo "--- :docker: login to ghcr.io"
printf '%s' "$GHCR_TOKEN" | docker login ghcr.io -u x-access-token --password-stdin
unset GHCR_TOKEN
trap 'docker logout ghcr.io >/dev/null 2>&1 || true; rm -rf "$CI_SCRATCH"' EXIT

echo "--- :whale: build ${REPO_IMAGE}:${version}"
docker build --pull -t "${REPO_IMAGE}:${version}" .

echo "--- :arrow_up: push ${REPO_IMAGE}:${version}"
docker push "${REPO_IMAGE}:${version}"

echo "--- :github: create the GitHub Release"
if gh release view "$version" --repo "$REPO_GH" >/dev/null 2>&1; then
  echo "GitHub Release $version already exists"
else
  gh release create "$version" \
    --repo "$REPO_GH" \
    --verify-tag \
    --generate-notes \
    --title "$version"
fi
