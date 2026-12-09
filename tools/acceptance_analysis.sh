#!/usr/bin/env bash
# 12장 분석 검수: A 생성·관리 한계 → B seed 1..5 생성·전체 분석(시간 측정) → 재현성 hash 2회.
# 이미 적재된 데이터셋은 건너뛴다. 대량 적재 직후에는 통계가 없어 실행 계획이 나빠지므로 postgres로 ANALYZE 한다.
# 원시 로그: var/acceptance/analysis/*.log
set -u
cd "$(dirname "$0")/.."
PY=.venv/Scripts/python
PSQL="/c/Program Files/PostgreSQL/16/bin/psql.exe"
OUT=var/acceptance/analysis
mkdir -p "$OUT"
export PYTHONUTF8=1

run() {  # name, cmd...
  local name=$1; shift
  local t0=$(date +%s)
  "$@" > "$OUT/$name.log" 2>&1
  local rc=$?
  echo "$(date +%H:%M:%S) $name rc=$rc sec=$(( $(date +%s) - t0 ))" | tee -a "$OUT/summary.txt"
}

exists() { [ "$("$PSQL" -w -U postgres -h localhost -d pilot -Atc "select count(*) from pilot.dataset where dataset_id='$1'")" = "1" ]; }
analyze() { "$PSQL" -w -U postgres -h localhost -d pilot -qc "ANALYZE" >/dev/null; }

exists A_s1 || { run gen_A_s1 $PY -m pilot.analysis.generator --kind A --seed 1 --dataset-id A_s1; analyze; }
[ -f var/models/control_limits.json ] || run ctrl_A_s1 $PY -m pilot.analysis.generator control-limits --dataset-id A_s1
for s in ${SEEDS:-1 2 3 4 5}; do
  exists B_s$s || { run gen_B_s$s $PY -m pilot.analysis.generator --kind B --seed $s --dataset-id B_s$s; analyze; }
  run stale_sweep_s$s $PY -m pilot.batch.p3 --once stale-sweep
  run full_B_s$s $PY -m pilot.batch.p3 --once analysis-full --dataset-id B_s$s --baseline-dataset-id A_s1
done
run hash_B_s1_a $PY -m pilot.analysis.generator --kind B --seed 1 --dataset-id B_s1 --dry-run-hash
run hash_B_s1_b $PY -m pilot.analysis.generator --kind B --seed 1 --dataset-id B_s1 --dry-run-hash
echo "$(date +%H:%M:%S) DONE" | tee -a "$OUT/summary.txt"
