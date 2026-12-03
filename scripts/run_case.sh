#!/bin/bash
# usage: run_case.sh <RUN CASE> <run id> [CASE DIR]
#   env: TRIGGER_BUG (default bug4; "custom" needs TRIGGER_ENDPOINT + TRIGGER_REGEX), GITLAB_TOKEN (required), BUDGET_H (default 0.5), STOP_ON_TRIGGER (default 1), ROOT (default /home/MINER/workdir/run)
# RUN CASE names the run folder (runs/<RUN CASE>_r<N>); CASE DIR (default = RUN CASE) selects cases/<CASE DIR>/{grammar.py,dict.json}.
# Derived from the A2 harness (same health check, state reset, watcher and outcome labels).
CASE=$1; N=$2; CDIR=${3:-$CASE}
ROOT=${ROOT:-/home/MINER/workdir/run}
RUN=$ROOT/runs/${CASE}_r${N}
BUDGET_H=${BUDGET_H:-0.5}
STOP_ON_TRIGGER=${STOP_ON_TRIGGER:-1}
PKL=/home/MINER/restler_bin_atten
B=http://gitlab.local:8929/api/v4
NETGLOB='Fuzz/RestlerResults/experiment*/logs/network.testing*.txt'

[ -n "$GITLAB_TOKEN" ] || { echo "GITLAB_TOKEN not set"; exit 5; }
[ -f "$ROOT/cases/$CDIR/grammar.py" ] || { echo "no case dir cases/$CDIR (run scripts/make_cases.sh)"; exit 6; }
if [ -e "$RUN/start_utc.txt" ]; then echo "run dir $RUN already used; refusing to overwrite"; exit 7; fi
mkdir -p "$RUN" && cd "$RUN" || exit 2

if ! curl -sf -H "PRIVATE-TOKEN: $GITLAB_TOKEN" $B/version > version_check.json; then
  echo GITLAB_DOWN > health_fail.txt; exit 3
fi
STRAG=$(for p in /proc/[0-9]*; do
  c=$(tr '\0' ' ' < $p/cmdline 2>/dev/null)
  case "$c" in *restler_bin_atten*|*attentionmodel*) echo "${p#/proc/} $c";; esac
done)
if [ -n "$STRAG" ]; then echo "$STRAG" > health_fail.txt; exit 4; fi

{ date -u +%FT%TZ; echo "--- state before reset"; ls -la --time-style=full-iso $PKL/*.pkl 2>&1; } > reset_log.txt
rm -f $PKL/mutationlist.pkl $PKL/dictrequestid.pkl $PKL/trainingset.pkl
{ echo "--- state after reset"; ls -la $PKL/*.pkl 2>&1; } >> reset_log.txt

cp $ROOT/cases/$CDIR/dict.json dict.json
cp $ROOT/cases/$CDIR/grammar.py grammar.py
cp $ROOT/cases/common/engine_settings.json .
cp $ROOT/cases/$CDIR/inject_report.json . 2>/dev/null
{
  echo "case=$CASE case_dir=$CDIR run=$N budget_h=$BUDGET_H stop_on_first_trigger=$([ "$STOP_ON_TRIGGER" = 1 ] && echo yes || echo no) stop_after_Done=yes"
  echo "host=$(hostname) nproc=$(nproc) kernel=$(uname -r)"
  md5sum dict.json grammar.py engine_settings.json
  echo "restler_fuzzable_int=$(python3 -c "import json;print(json.load(open('dict.json'))['restler_fuzzable_int'])")"
  echo "restler_custom_payload=$(python3 -c "import json;print(json.load(open('dict.json')).get('restler_custom_payload'))")"
} > meta.txt

stop_engine() {
  pkill -TERM -f restler_bin_atten
  sleep 10
  pkill -KILL -f restler_bin_atten
}

watch() {
  local out=/tmp/watch_${CASE}_${N}.json
  while sleep 15; do
    NET=$(ls $NETGLOB 2>/dev/null | head -1)
    ES=Fuzz/EngineStdOut.txt; [ -f "$ES" ] || ES=/dev/null
    if [ -n "$NET" ] && [ "$STOP_ON_TRIGGER" = 1 ]; then
      python3 $ROOT/scripts/detect_bug_trigger.py "$ES" "$NET" ${TRIGGER_BUG:-bug4} "$out" >/dev/null 2>&1
      if grep -q '"triggered": true' "$out" 2>/dev/null; then
        date -u +%FT%TZ > stopped_on_trigger_utc.txt; stop_engine; return
      fi
    fi
    if grep -q '^Done\.' "$ES" 2>/dev/null; then
      date -u +%FT%TZ > engine_done_utc.txt; sleep 60; stop_engine; return
    fi
  done
}

date -u +%FT%TZ > start_utc.txt
watch & WPID=$!
timeout --kill-after=15s $(python3 -c "print(int($BUDGET_H*3600)+300)") \
  $PKL/restler/Restler fuzz \
  --grammar_file grammar.py --dictionary_file dict.json \
  --settings engine_settings.json --no_ssl \
  --token_refresh_command "$ROOT/scripts/token_refresh.sh" \
  --token_refresh_interval 999999 --time_budget $BUDGET_H \
  > stdout.txt 2> stderr.txt
echo $? > exit_status.txt
date -u +%FT%TZ > end_utc.txt
kill $WPID 2>/dev/null; wait $WPID 2>/dev/null
tail -n 20 stdout.txt > ending.txt

NETS=$(ls $NETGLOB 2>/dev/null)
echo "$NETS" | grep -c . > netlog_count.txt
NET=$(echo "$NETS" | head -1)
ES=Fuzz/EngineStdOut.txt; [ -f "$ES" ] || ES=/dev/null
python3 $ROOT/scripts/detect_bug_trigger.py "$ES" "$NET" ${TRIGGER_BUG:-bug4} result.json > detect_out.txt 2>&1
grep -o "^20[0-9-]* [0-9:.]*" "$NET" 2>/dev/null | tail -1 > last_request_ts.txt
if grep -q '"triggered": true' result.json 2>/dev/null; then OUT=TRIGGERED
elif [ -e engine_done_utc.txt ] || grep -q '^Done\.' "$ES" 2>/dev/null; then OUT=COMPLETED_NO_TRIGGER
else OUT=KILLED_OR_INCOMPLETE; fi
echo $OUT > outcome.txt
echo "done $(date -u +%FT%TZ)" >> meta.txt
