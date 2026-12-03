#!/bin/bash
# Build cases/<ID>/{grammar.py,dict.json,inject_report.json,grammar.diff} for every row of cases/case_index.csv.
# Runs on the host or in the container; needs python3 (+ PyYAML for the YAML spec).  Takes ~1 s.
#   bash scripts/make_cases.sh
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd); cd "$ROOT"
C=cases/common
tail -n +2 cases/case_index.csv | while IFS=, read -r ID ROLE DICT MODE BOUNDS EXPECT; do
  OUT=cases/$ID; rm -rf "$OUT"; mkdir -p "$OUT"
  if [ "$MODE" = "baseline" ]; then
    cp $C/grammar.py "$OUT/grammar.py"; cp "cases/$DICT" "$OUT/dict.json"       # unchanged A2 baseline input
    echo "{\"mode\":\"baseline (no tool)\"}" > "$OUT/inject_report.json"
  else
    EXTRA=(); [ -n "$BOUNDS" ] && EXTRA=(--boundaries "$BOUNDS")
    python3 src/boundary_inject.py --swagger $C/gitlab-groups-bugs.yaml --grammar $C/grammar.py \
      --dict "cases/$DICT" --out-dir "$OUT" --mode "$MODE" --settings $C/engine_settings.json "${EXTRA[@]}" | sed "s/^/[$ID] /"
  fi
done
( cd cases && for f in */grammar.py */dict.json; do md5sum "$f"; done ) > cases/common/case_md5sums.txt
echo "wrote cases/*/ and cases/common/case_md5sums.txt"
