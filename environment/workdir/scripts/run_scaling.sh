#!/bin/bash
# Resumable scaling runs on the local stub server.  RUN INSIDE THE a3-miner container, from the workdir.
#   bash scripts/run_scaling.sh smoke          # 1 rep, layout S, n=3, k=4, 1-minute budgets (about 10 min)
#   nohup bash scripts/run_scaling.sh grid  > runs/scaling.out 2>&1 &      # main grid, layout S (mixed)
#   nohup bash scripts/run_scaling.sh gridA > runs/scalingA.out 2>&1 &     # side grid, layout A (all params bounded)
#   bash scripts/run_scaling.sh status
# env: GRID_N (S: "1 3 6 12"; A: "6 12"), GRID_K (S: "2 4 8 16"; A: "4 16"), REPS (3), BUDGET_H (0.05 = 3 min), PORT (8099)
# Layout S: 1 bounded target + (n-1) plain integer params.  Layout A: all n params bounded (rule selects all).
# For every (rep, n): start the stub for n, then for every k run cfg z (baseline with 0 in the shared dictionary)
# and cfg p (prototype); cfg b (no-zero baseline) exists only for the sanity cell S n=3,k=4.
# Failed/incomplete runs are kept (renamed *_incomplete_*), never overwritten; finished runs are skipped.
ROOT=${ROOT:-/home/MINER/workdir/run}; cd "$ROOT" || exit 2
RUNS=$ROOT/runs; mkdir -p "$RUNS"; LOG=$RUNS/scaling_log.txt
REPS=${REPS:-3}; BUDGET_H=${BUDGET_H:-0.05}; PORT=${PORT:-8099}
export STUB_URL=http://localhost:$PORT STOP_ON_TRIGGER=1
STUBPID=

start_stub() {      # start_stub <layout> <n>
  python3 stub/stub_server.py --config cases/scaling/stub_$1_n$2.json --port $PORT > "$RUNS/stub_$1_n$2.log" 2>&1 & STUBPID=$!
  for i in $(seq 1 20); do curl -sf $STUB_URL/api/v4/version >/dev/null && return 0; sleep 0.5; done
  echo "$(date -u +%FT%TZ) stub for $1 n=$2 did not start" >> "$LOG"; return 1
}
stop_stub() { [ -n "$STUBPID" ] && kill $STUBPID 2>/dev/null; wait $STUBPID 2>/dev/null; STUBPID=; }
trap stop_stub EXIT

one() {            # one <case id> <rep> <target param> <budget_h>
  local C=$1 R=$2 TGT=$3 BUD=$4 DIR=$RUNS/${1}_r${2}
  [ -e "$DIR/outcome.txt" ] && return 0
  [ -e "$DIR" ] && mv "$DIR" "${DIR}_incomplete_$(date -u +%H%M%S)"
  [ -f "cases/$C/grammar.py" ] || { echo "$(date -u +%FT%TZ) missing cases/$C" >> "$LOG"; return 1; }
  pkill -KILL -f restler_bin_atten 2>/dev/null; sleep 3
  ( export TRIGGER_BUG=custom TRIGGER_ENDPOINT='/items?' TRIGGER_REGEX="[?&]${TGT}=0(?![0-9])" BUDGET_H=$BUD
    bash scripts/run_stub_case.sh "$C" "$R" "$C" ) > /dev/null 2>&1
  echo "$C r$R target=$TGT budget_h=$BUD exit=$? outcome=$(cat $DIR/outcome.txt 2>/dev/null || echo MISSING) $(date -u +%FT%TZ)" >> "$LOG"
}

run_layout() {      # run_layout <layout> <rep id>
  local L=$1 RID=$2 N K CFG TGT
  for N in $GRID_N; do
    start_stub $L $N || continue
    TGT=$(python3 -c "import json;print(json.load(open('cases/scaling/stub_${L}_n${N}.json'))['target'])")
    for K in $GRID_K; do
      for CFG in z p b; do
        [ -d cases/${L}n${N}k${K}${CFG} ] && one ${L}n${N}k${K}${CFG} $RID $TGT $BUDGET_H
      done
    done
    stop_stub
  done
}

case "$1" in
  smoke) GRID_N=3; GRID_K=4; BUDGET_H=0.0167
         run_layout S smoke ;;
  grid)  GRID_N=${GRID_N:-"1 3 6 12"}; GRID_K=${GRID_K:-"2 4 8 16"}
         for R in $(seq 1 $REPS); do run_layout S $R; done ;;
  gridA) GRID_N=${GRID_N:-"6 12"}; GRID_K=${GRID_K:-"4 16"}
         for R in $(seq 1 $REPS); do run_layout A $R; done ;;
  status) cat $RUNS/[SA]n*/outcome.txt 2>/dev/null | sort | uniq -c; tail -n 15 "$LOG"; exit 0 ;;
  *) sed -n 2,13p "$0"; exit 1 ;;
esac
echo "$(date -u +%FT%TZ) finished $1" >> "$LOG"
