#!/usr/bin/env bash
# Linux(Ubuntu) 판 ollama_cpu.ps1. Ollama 를 CPU 전용(GPU 숨김), 낮은 우선순위로 띄운다 (설계서 3장, 11.3).
# 권장은 systemd 서비스 설정(docs/리눅스_배포.md 의 ollama override). 이 스크립트는 서비스가 없을 때의 대체 실행이다.
set -euo pipefail
if curl -fs http://127.0.0.1:11434/api/version >/dev/null; then echo "ollama already up"; exit 0; fi
log="${PILOT_LOG_DIR:-/opt/pilot/var/logs}/ollama-cpu.log"
CUDA_VISIBLE_DEVICES=-1 OLLAMA_HOST=127.0.0.1:11434 OLLAMA_VULKAN=0 nohup nice -n 10 ollama serve >>"$log" 2>&1 &
for _ in $(seq 30); do
  if curl -fs http://127.0.0.1:11434/api/version >/dev/null; then echo "ollama CPU ready pid=$!"; exit 0; fi
  sleep 1
done
echo "ollama did not become ready in 30s" >&2; exit 1
