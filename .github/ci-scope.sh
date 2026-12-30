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
  trap 'rm -f "$files" "$files.old" "$files.new"' EXIT
  git diff --no-renames --name-only -z "$base" HEAD -- >"$files"
  while IFS= read -r -d '' path; do
    case "$path" in
      website/*) site=true ;;
      README.md|CHANGELOG.md|CONTRIBUTING.md|.github/ISSUE_TEMPLATE/*.md|.github/PULL_REQUEST_TEMPLATE.md) ;;
      .github/workflows/ci.yml)
        ci=true
        # The service qualification job is last. Compare the full runner and
        # step definitions, including the previous single-job workflow.
        qualification() {
          local job=qualification
          if ! git show "$1:$path" | grep -x '  qualification:' >/dev/null; then job=test; fi
          git show "$1:$path" | awk -v header="  $job:" '
            $0 == header { job=1; next }
            /^  [^ ]/ { job=0 }
            job && /^    runs-on:/ { copy=1 }
            copy { print }
            END { if (!copy) exit 1 }
          '
        }
        if ! qualification "$base" >"$files.old" || ! qualification HEAD >"$files.new" ||
           ! cmp -s "$files.old" "$files.new"; then
          service=true
        fi
        ;;
      .github/ci-scope.sh|.buildkite/upload.sh) ci=true ;;
      *) service=true ;;
    esac
  done <"$files"
fi
if [[ "$ci" == true ]]; then
  site=true
fi
if [[ "$service" == false ]]; then site=true; fi
printf 'site=%s\nservice=%s\nci=%s\n' "$site" "$service" "$ci"
