#!/bin/bash
# usage: batch.sh <plan>      plans: baseline | prototype | ablation | window | interleaved | dry
# Every entry is "<run case> <run id> [case dir]".  Env STOP_ON_TRIGGER / BUDGET_H pass through.
ROOT=${ROOT:-/home/MINER/workdir/run}; mkdir -p $ROOT/runs
plan() {
  case "$1" in
    baseline)    for n in 1 2 3; do for c in Pb Cb Vb; do echo "$c $n"; done; done ;;
    prototype)   for n in 1 2 3; do for c in Pp Cp Vp; do echo "$c $n"; done; done ;;
    ablation)    for n in 1 2 3; do for c in Pz Pa; do echo "$c $n"; done; done ;;
    interleaved) for n in 1 2 3; do for c in Pb Pp Cb Cp Vb Vp; do echo "$c $n"; done; done ;;
    window)      for n in 1 2 3; do echo "Pw $n Pp"; done ;;    # Pp grammar, no early stop (set STOP_ON_TRIGGER=0 BUDGET_H=0.25)
    dry)         echo "Pp dry1"; echo "Pb dry1" ;;
  esac
}
plan "$1" | while read -r c n d; do
  $ROOT/scripts/run_case.sh $c $n $d
  echo "$c $n $d exit=$? $(date -u +%FT%TZ)" >> $ROOT/runs/batch_log.txt
done
