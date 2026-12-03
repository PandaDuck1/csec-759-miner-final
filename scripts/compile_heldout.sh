#!/bin/bash
# Compile each held-out spec with MINER's RESTler compiler.  RUN INSIDE THE a3-miner CONTAINER:
#   docker exec -it a3-miner bash -c "cd /home/MINER/workdir/run && bash scripts/compile_heldout.sh"
# Output: cases/heldout/compiled/<family>/{grammar.py,dict.json,config.json}   (~1 min total)
set -euo pipefail
ROOT=${ROOT:-/home/MINER/workdir/run}; cd "$ROOT"
COMPILER=/home/MINER/restler_bin_atten/compiler/Restler.CompilerExe
for SPEC in cases/heldout/specs/*.yaml; do
  FAM=$(basename "$SPEC" .yaml); OUT="$ROOT/cases/heldout/compiled/$FAM"
  rm -rf "$OUT"; mkdir -p "$OUT"
  cat > "$OUT/config.json" <<JSON
{
  "SwaggerSpecFilePath": ["$ROOT/$SPEC"],
  "GrammarOutputDirectoryPath": "$OUT/Compile",
  "IncludeOptionalParameters": true,
  "UseQueryExamples": true,
  "UseBodyExamples": true,
  "DiscoverExamples": false,
  "DataFuzzing": true,
  "ReadOnlyFuzz": false,
  "ResolveQueryDependencies": true,
  "ResolveBodyDependencies": true,
  "UseRefreshableToken": true,
  "AllowGetProducers": false
}
JSON
  ( cd "$OUT" && "$COMPILER" config.json > compile_stdout.txt 2> compile_stderr.txt ) || { echo "compile FAILED for $FAM (see $OUT/compile_stderr.txt)"; exit 1; }
  cp "$OUT/Compile/grammar.py" "$OUT/grammar.py"; cp "$OUT/Compile/dict.json" "$OUT/dict.json"
  echo "$FAM: $(grep -c restler_fuzzable_int $OUT/grammar.py) integer primitives, $(grep -c 'Endpoint:' $OUT/grammar.py) endpoint(s)"
  grep -n "Endpoint:\|_int(\|per_page\|page=\|min_access" "$OUT/grammar.py" | head -8
done
