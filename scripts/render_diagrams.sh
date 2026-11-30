#!/usr/bin/env bash
# Render every diagrams/*.dot file to SVG and PNG.
#   bash scripts/render_diagrams.sh            render all diagrams
#   bash scripts/render_diagrams.sh er_chen    render one diagram (name without .dot)
#
# Uses a local Graphviz `dot` if one is installed. Otherwise Graphviz runs in
# Docker: a small image (cis421-graphviz:local) is built once from alpine.
# The layout engine is chosen per file by a "// engine: <name> [flags]"
# comment on the first line of the .dot file (default: dot). The ER diagrams
# use "neato -n2" (fixed hand-chosen positions from diagrams/gen_er.py).
set -euo pipefail
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*'
cd "$(dirname "$0")/../diagrams"

DPI="${DPI:-200}"
IMAGE=cis421-graphviz:local

run_gv() {  # $1 = engine, rest = args (paths relative to diagrams/)
  local engine="$1"; shift
  if command -v "$engine" >/dev/null 2>&1; then
    "$engine" "$@"
  else
    if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
      echo "Building $IMAGE (one time)..." >&2
      docker build -q -t "$IMAGE" - >/dev/null <<'EOF'
FROM alpine:3.20
RUN apk add --no-cache graphviz font-dejavu fontconfig && fc-cache -f
WORKDIR /work
EOF
    fi
    local here
    here="$(pwd -W 2>/dev/null || pwd)"
    docker run --rm -v "$here:/work" -w /work "$IMAGE" "$engine" "$@"
  fi
}

if [[ $# -gt 0 ]]; then
  files=("${@/%/.dot}")
else
  files=(*.dot)
fi

for f in "${files[@]}"; do
  name="${f%.dot}"
  # first line may be e.g. "// engine: neato -n2" (engine plus its flags)
  read -r -a cmd <<<"$(head -n 1 "$f" | sed -n 's#^// *engine: *##p')"
  [[ ${#cmd[@]} -gt 0 ]] || cmd=(dot)
  run_gv "${cmd[@]}" -Tsvg "$f" -o "$name.svg"
  run_gv "${cmd[@]}" -Tpng -Gdpi="$DPI" "$f" -o "$name.png"
  echo "rendered $name (${cmd[*]}): $name.svg, $name.png"
done
