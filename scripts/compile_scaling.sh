#!/bin/bash
# Compile the synthetic scaling specs.  RUN INSIDE THE a3-miner CONTAINER (no stub or GitLab needed):
#   docker exec -it a3-miner bash -c "cd /home/MINER/workdir/run && python3 scripts/gen_scaling.py && bash scripts/compile_scaling.sh"
set -euo pipefail
ROOT=${ROOT:-/home/MINER/workdir/run}; cd "$ROOT"
COMPILER=/home/MINER/restler_bin_atten/compiler/Restler.CompilerExe
for SPEC in cases/scaling/specs/*_n*.yaml; do
  FAM=$(basename "$SPEC" .yaml); OUT="$ROOT/cases/scaling/compiled/$FAM"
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
  "UseRefreshableToken": false,
  "AllowGetProducers": false
}
JSON
  ( cd "$OUT" && "$COMPILER" config.json > compile_stdout.txt 2> compile_stderr.txt ) || { echo "compile FAILED for $FAM (see $OUT/compile_stderr.txt)"; exit 1; }
  cp "$OUT/Compile/grammar.py" "$OUT/grammar.py"
  echo "$FAM: $(grep -c restler_fuzzable_int $OUT/grammar.py) integer primitives (expected: S_n -> 1 bounded + n-1 plain, A_n -> n; n = ${FAM#*_n})"
done
