#!/bin/bash
# Q7 helper: find probe-verified integer-boundary failures on OTHER endpoints (held-out cases) before any fuzzing.
# usage: GITLAB_TOKEN=... bash scripts/probe_boundaries.sh "/projects" "/users" "/projects/1/repository/commits" ...
# For each endpoint and each integer-like parameter in PARAMS, sends 0, -1, 2147483648 and records the status code.
# Any 5xx is a CANDIDATE held-out case (re-probe it twice; keep it only if reproducible).
B=${B:-http://gitlab.local:8929/api/v4}; PARAMS=${PARAMS:-"per_page page limit offset id min_access_level"}
[ -n "$GITLAB_TOKEN" ] || { echo "set GITLAB_TOKEN"; exit 5; }
mkdir -p raw/heldout_probe; OUT=raw/heldout_probe/probe_$(date -u +%Y%m%dT%H%M%SZ).tsv
printf 'endpoint\tparam\tvalue\tstatus\n' > "$OUT"
for ep in "$@"; do for p in $PARAMS; do for v in 0 -1 2147483648; do
  code=$(curl -s -o /dev/null -w '%{http_code}' -H "PRIVATE-TOKEN: $GITLAB_TOKEN" "$B$ep?$p=$v")
  printf '%s\t%s\t%s\t%s\n' "$ep" "$p" "$v" "$code" >> "$OUT"
done; done; done
echo "wrote $OUT"; awk -F'\t' '$4>=500' "$OUT"
