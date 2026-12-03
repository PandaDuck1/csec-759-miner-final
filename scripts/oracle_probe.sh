#!/bin/bash
# Expected results established WITHOUT the fuzzer: authenticated curl against the local GitLab (course-approved target).
# usage: GITLAB_TOKEN=... bash scripts/oracle_probe.sh [outdir]      (default raw/oracle)
# Records status line + headers for each probe.  Do not commit the token (it is only read from the environment).
B=${B:-http://gitlab.local:8929/api/v4}; OUT=${1:-raw/oracle}; mkdir -p "$OUT"
[ -n "$GITLAB_TOKEN" ] || { echo "set GITLAB_TOKEN"; exit 5; }
probe() {  # name, query
  { echo "# GET /groups?$2   $(date -u +%FT%TZ)"; curl -s -D - -o /dev/null -H "PRIVATE-TOKEN: $GITLAB_TOKEN" "$B/groups?$2" | sed 's/\r$//'; } > "$OUT/auth_$1.txt"
  echo "$1: $(grep -m1 '^HTTP' "$OUT/auth_$1.txt")"
}
curl -s -H "PRIVATE-TOKEN: $GITLAB_TOKEN" $B/version > $OUT/auth_gitlab_version.json
probe per_page_0 "per_page=0";  probe per_page_1 "per_page=1";  probe per_page_neg1 "per_page=-1"
probe page_0 "page=0";          probe page_neg1 "page=-1";      probe page_1 "page=1"
probe min_access_level_0 "min_access_level=0"; probe min_access_level_10 "min_access_level=10"
probe combo_pp0_mal1  "per_page=0&min_access_level=1"           # prototype can send min_access_level=1 with per_page=0
probe combo_pp0_mal10 "per_page=0&min_access_level=10"
probe combo_pp0_mal0  "per_page=0&min_access_level=0"           # expected 400: min_access_level=0 masks the bug (reason for scoping)
probe combo_stats_mal10 "statistics=true&min_access_level=10"   # Bug 3 (regression candidate)
