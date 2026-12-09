#!/usr/bin/env bash
# 12장 분석 검수: A 생성·관리 한계 → B seed 1..5 생성·전체 분석(시간 측정) → 재현성 hash 2회.
# 원시 로그: var/acceptance/analysis/*.log
set -u
cd "$(dirname "$0")/.."
PY=.venv/Scripts/python
OUT=var/acceptance/analysis
mkdir -p "$OUT"
export PYTHONUTF8=1

run() {  # name, cmd...
  local name=$1; shift
  local t0=$(date +%s)
  "$@" > "$OUT/$name.log" 2>&1
  local rc=$?
  echo "$name rc=$rc sec=$(( $(date +%s) - t0 ))" | tee -a "$OUT/summary.txt"
}

: > "$OUT/summary.txt"
run gen_A_s1 $PY -m pilot.analysis.generator --kind A --seed 1 --dataset-id A_s1
run ctrl_A_s1 $PY -m pilot.analysis.generator control-limits --dataset-id A_s1
for s in 1 2 3 4 5; do
  run gen_B_s$s $PY -m pilot.analysis.generator --kind B --seed $s --dataset-id B_s$s
  run full_B_s$s $PY -m pilot.batch.p3 --once analysis-full --dataset-id B_s$s --baseline-dataset-id A_s1
done
run hash_B_s1_a $PY -m pilot.analysis.generator --kind B --seed 1 --dataset-id B_s1 --dry-run-hash
run hash_B_s1_b $PY -m pilot.analysis.generator --kind B --seed 1 --dataset-id B_s1 --dry-run-hash
echo DONE | tee -a "$OUT/summary.txt"
