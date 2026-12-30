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
        # Compare the complete job and workflow defaults regardless of key order.
        # The original single-job workflow called this job "test".
        git show "$base:$path" >"$files.old" || service=true
        git show "HEAD:$path" >"$files.new" || service=true
        if ! ruby -ryaml - "$files.old" "$files.new" <<'RUBY'
before, after = ARGV.map { |file| YAML.safe_load(File.read(file)) }
old_jobs = before.delete("jobs")
current = after.delete("jobs").fetch("qualification")
if old_jobs.keys == ["test"]
  previous = old_jobs.fetch("test").merge(
    "needs" => "scope", "if" => "needs.scope.outputs.service == 'true'"
  )
else
  previous = old_jobs.fetch("qualification")
end
exit(before == after && previous == current)
RUBY
        then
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
