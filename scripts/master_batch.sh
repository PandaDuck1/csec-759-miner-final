#!/bin/bash
# Resumable overnight batch.  Run INSIDE the a3-miner container, from the workdir:
#   export GITLAB_TOKEN=...                       # same token you used for curl
#   bash scripts/master_batch.sh smoke            # ~20 min: every case type once with a 1-minute budget
#   nohup bash scripts/master_batch.sh tier1 > runs/master_tier1.out 2>&1 &
#   bash scripts/master_batch.sh status           # progress summary any time
# Tiers:
#   smoke  one 1-minute run of every held-out case + groups (Pp, Pb) + cost-run variants, IDs "<case>_rsmoke"
#   tier1  held-out effectiveness: 3 repetitions, interleaved (Hcb Hcs Hcp Hcz Hbb Hbs Hbp Hbz Hkb Hkp)
#   cost   non-stopping 10-minute cost runs, 3 reps: Pb/Pp (groups), Hcb/Hcp (commits)   [run names "<case>w"]
#   tier2  repetitions 4-5 of tier1, plus the post-hoc Hcx variant x5
# Resumable: a run whose directory already has outcome.txt is skipped; a directory without it (crash)
# is renamed *_incomplete_<time> (kept as evidence) and the run is repeated.  Failures never stop the batch.
ROOT=${ROOT:-/home/MINER/workdir/run}; cd "$ROOT" || exit 2
RUNS=$ROOT/runs; mkdir -p "$RUNS"; LOG=$RUNS/batch_log.txt
B=http://gitlab.local:8929/api/v4
[ -n "$GITLAB_TOKEN" ] || { echo "GITLAB_TOKEN not set"; exit 5; }

budget_of() { python3 - "$1" <<'PY'
import csv,sys
for r in csv.DictReader(open('cases/heldout/case_index.csv')):
    if r['ID']==sys.argv[1]: print(r['budget_h']); break
else: print('0.5')
PY
}

wait_health() {          # wait up to 30 min for GitLab
  for i in $(seq 1 30); do
    curl -sf -m 20 -H "PRIVATE-TOKEN: $GITLAB_TOKEN" $B/version >/dev/null && return 0
    echo "$(date -u +%FT%TZ) GitLab not healthy (attempt $i)" >> "$LOG"; sleep 60
  done; return 1
}

one() {                  # one <run case> <n> <case dir> <budget_h> <stop_on_trigger>
  local C=$1 N=$2 D=$3 BUD=$4 STOP=$5 DIR=$RUNS/${1}_r${2} FAM=${3:0:2}
  if [ -e "$DIR/outcome.txt" ]; then return 0; fi
  if [ -e "$DIR" ]; then mv "$DIR" "${DIR}_incomplete_$(date -u +%H%M%S)"; fi
  pkill -KILL -f restler_bin_atten 2>/dev/null; sleep 3
  FREE=$(df -Pk "$ROOT" | awk 'NR==2{print int($4/1024)}')
  if [ "$FREE" -lt 2000 ]; then echo "$(date -u +%FT%TZ) STOP: only ${FREE} MB free" >> "$LOG"; exit 9; fi
  wait_health || { echo "$(date -u +%FT%TZ) SKIP $C r$N (GitLab down)" >> "$LOG"; return 1; }
  ( if [ "$FAM" = Hc ] || [ "$FAM" = Hb ] || [ "$FAM" = Hk ]; then eval "$(python3 scripts/trigger_env.py $FAM)"; fi
    export BUDGET_H=$BUD STOP_ON_TRIGGER=$STOP ROOT
    bash scripts/run_case.sh "$C" "$N" "$D" ) > /dev/null 2>&1
  echo "$C r$N dir=$D budget_h=$BUD stop=$STOP exit=$? outcome=$(cat $DIR/outcome.txt 2>/dev/null || echo MISSING) $(date -u +%FT%TZ)" >> "$LOG"
}

HELD="Hcb Hcs Hcp Hcz Hbb Hbs Hbp Hbz Hkb Hkp"
case "$1" in
  smoke)
    for c in $HELD; do one $c smoke $c 0.0167 1; done
    one Pb smoke Pb 0.0167 1; one Pp smoke Pp 0.0167 1
    one Hcbw smoke Hcb 0.0167 0; one Hcpw smoke Hcp 0.0167 0 ;;
  tier1)
    for n in 1 2 3; do for c in $HELD; do one $c $n $c "$(budget_of $c)" 1; done; done ;;
  cost)
    for n in 1 2 3; do
      one Pbw $n Pb 0.1667 0; one Ppw $n Pp 0.1667 0
      one Hcbw $n Hcb 0.1667 0; one Hcpw $n Hcp 0.1667 0
    done ;;
  tier2)
    for n in 4 5; do for c in $HELD; do one $c $n $c "$(budget_of $c)" 1; done; done
    for n in 1 2 3 4 5; do one Hcx $n Hcx "$(budget_of Hcx)" 1; done ;;
  status)
    echo "completed runs by outcome:"; cat $RUNS/*/outcome.txt 2>/dev/null | sort | uniq -c
    echo "last 15 log lines:"; tail -n 15 "$LOG" ;;
  *) sed -n 2,14p "$0"; exit 1 ;;
esac
echo "$(date -u +%FT%TZ) finished $1" >> "$LOG"
