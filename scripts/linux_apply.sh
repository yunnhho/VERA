#!/usr/bin/env bash
# Ubuntu 서버의 배포 사본에서 한 번 실행한다: *_linux 이식본을 원본 자리에 덮어써 Linux 판으로 만든다.
# Windows 개발 저장소에서는 실행하지 않는다 (원본 Windows 파일이 바뀐다). 되돌리기: git checkout -- <파일>
# usage: scripts/linux_apply.sh [--dry-run]
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
[[ "$(uname -s)" == "Linux" ]] || { echo "Linux 에서만 실행한다" >&2; exit 1; }
pairs=(
  "pilot/proc_linux.py:pilot/proc.py"
  "pilot/ops/supervisor_linux.py:pilot/ops/supervisor.py"
  "pilot/ops/backup_linux.py:pilot/ops/backup.py"
  "pilot/batch/p3_linux.py:pilot/batch/p3.py"
  "tools/longrun_linux.py:tools/longrun.py"
  "tools/fault_tests_linux.py:tools/fault_tests.py"
  "config/pilot_linux.toml:config/pilot.toml"
)
for p in "${pairs[@]}"; do
  src="${p%%:*}"; dst="${p##*:}"
  if [[ "${1:-}" == "--dry-run" ]]; then echo "$src -> $dst"; else cp "$src" "$dst"; echo "applied $src -> $dst"; fi
done
chmod +x scripts/*_linux.sh
