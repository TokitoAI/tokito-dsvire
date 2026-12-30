#!/usr/bin/env bash
# Assemble an allowlisted archive that can be served without Python or Node.
set -euo pipefail
out=${1:?usage: bash website/tests/package.sh /absolute/output.tar.gz}
[[ "$out" = /* ]]
cd "$(dirname "$0")/../public"
files=(index.html assets/{app.js,bench-data.js,site.css,tokito-mark.svg,ibm-plex-OFL.txt,tokito-mcp-MIT.txt}
       assets/ibm-plex-{sans,mono}-{400,500}.woff2 assets/ibm-plex-sans-600.woff2)
for file in "${files[@]}"; do
  [[ -f "$file" && -s "$file" && ! -L "$file" ]] || { echo "Invalid file: $file" >&2; exit 1; }
done
diff -u <(printf '%s\n' "${files[@]}" | LC_ALL=C sort) <(find . ! -type d -print | sed 's|^./||' | LC_ALL=C sort)
tar -czf "$out" "${files[@]}"
