#!/usr/bin/env bash
# Compare the actual trees, including both sides of renames. Unknown paths
# always require service checks. A missing base (e.g. a new branch) runs both.
set -euo pipefail
base=${1:-}
site=false
service=false
ci=false
if [[ ! "$base" =~ ^[a-f0-9]{40}$ ]] || ! git cat-file -e "$base^{commit}" 2>/dev/null; then
  site=true
  service=true
else
  files=$(mktemp)
  trap 'rm -f "$files"' EXIT
  git diff --no-renames --name-only -z "$base" HEAD -- >"$files"
  while IFS= read -r -d '' path; do
    case "$path" in
      website/*) site=true ;;
      README.md|CHANGELOG.md|CONTRIBUTING.md|.github/ISSUE_TEMPLATE/*.md|.github/PULL_REQUEST_TEMPLATE.md) ;;
      .github/workflows/ci.yml|.github/ci-scope.sh|.buildkite/upload.sh) ci=true ;;
      *) service=true ;;
    esac
  done <"$files"
fi
# CI-only maintenance exercises both lanes. When shipping the site and its
# checks together, the presence of any service file still selects both.
if [[ "$ci" == true && "$site" == false ]]; then
  service=true
  site=true
fi
if [[ "$service" == false ]]; then site=true; fi
printf 'site=%s\nservice=%s\n' "$site" "$service"
