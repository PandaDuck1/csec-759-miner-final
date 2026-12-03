#!/bin/bash
# Reproducible checks -> derived/checks.txt   (run from anywhere: bash scripts/derive_checks.sh)
ROOT=$(cd "$(dirname "$0")/.." && pwd); cd "$ROOT"; mkdir -p derived
R=raw/runs; [ -d $R ] || R=runs
{
echo "== oracle status lines (raw/oracle/*.txt)"; grep -H "^HTTP" raw/oracle/*.txt 2>/dev/null
echo; echo "== case file checksums match cases/common/case_md5sums.txt"; (cd cases && md5sum -c common/case_md5sums.txt 2>&1 | grep -v ': OK$' || echo "all OK")
echo; echo "== outcome and exit status per run"
for d in $R/*_r*; do echo "$(basename $d) outcome=$(cat $d/outcome.txt 2>/dev/null) exit=$(cat $d/exit_status.txt 2>/dev/null) stopped_on_trigger=$([ -e $d/stopped_on_trigger_utc.txt ] && echo yes || echo no)"; done
echo; echo "== trigger request parameters per run"
for d in $R/*_r*; do o=$(grep -h "Request:" $d/detect_out.txt 2>/dev/null | sed -E 's/.*GET \/api\/v4\/groups\?//; s/&owned.*//'); echo "$(basename $d): ${o:-none}"; done
echo; echo "== per_page values actually sent (Sending lines only) -- prototype runs must show 0 and -1"
for d in $R/*_r*; do echo "$(basename $d): $(grep -h 'Sending:' $d/Fuzz/RestlerResults/experiment*/logs/network.testing*.txt 2>/dev/null | grep -o 'per_page=[^&]*' | sort | uniq -c | tr '\n' ' ')"; done
echo; echo "== min_access_level values sent (Pa should show 0 and -1; others only the shared list)"
for d in $R/*_r*; do echo "$(basename $d): $(grep -h 'Sending:' $d/Fuzz/RestlerResults/experiment*/logs/network.testing*.txt 2>/dev/null | grep -o 'min_access_level=[^&]*' | sort | uniq -c | tr '\n' ' ')"; done
echo; echo "== state after reset (first line) per run"
for d in $R/*_r*; do echo "$(basename $d): $(sed -n '/after reset/,$p' $d/reset_log.txt 2>/dev/null | tail -n +2 | head -1)"; done
echo; echo "== grammar md5 inside each run folder (baseline IDs must be 2055446d...)"
for d in $R/*_r*; do echo "$(basename $d): $(grep grammar.py $d/meta.txt | head -1)"; done
} > derived/checks.txt
cat derived/checks.txt
