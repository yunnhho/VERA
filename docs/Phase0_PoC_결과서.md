# Phase 0 PoC 결과서 (설계서 11장)

측정일: 2026-12-09 · 장비: GTX 1650 Ti 4GB (드라이버 621.47, CUDA 13.5), Ryzen 7 4800H 8C/16T, RAM 16GB · Python 3.12.10, torch 2.11.0+cu128, transformers 5.27.0, Ollama 0.40.21
원시 로그: `var/phase0/*.json` (백업 대상) · 재현: `python -m tools.phase0_bench infer|train`, `python -m tools.phase0_llm_impact`

## 결론

| 항목 | 결과 | 판정 |
| --- | --- | --- |
| 11.1 학습 | 640×640, 배치 4, **fp32**: 최대 VRAM 2,692 MiB, OOM 없이 1 epoch(1,000장) 128초 → 72 epoch ≈ 2.6시간 | 통과 |
| 11.2 추론 | 상주 VRAM 262 MiB(torch reserved), p50 42.0 / p95 45.2 / p99 48.1 / 최대 64.7 ms, 23.6장/초 | 통과 |
| 11.3 CPU LLM | GPU 미사용(100% CPU), 로드 2.9~3.8초, 리포트 600토큰 124초(num_thread=1), RAM 피크 13.6 GiB, 언로드 후 복귀, P2 p95 +10.1% | 통과 (num_thread=1 조건) |
| 11.4 장시간 운영 | 전체 프로세스 구현 후 측정 | 미측정 |

**확정한 모델·실행 방식**

- 비전: RT-DETR-R18 (`PekingU/rtdetr_r18vd`, HF Transformers 구현). 11.5 대체 후보로 넘어갈 필요 없음.
- 학습: **AMP 끔**. fp16 autocast에서 첫 step부터 예측 box가 NaN이 됨(GTX 16 시리즈, Tensor Core 없음). fp32로도 VRAM 기준 안에 들어오므로 설계서 11.1의 "AMP 적용" 기준 설정을 fp32로 바꾼다. grad clip 0.1.
- LLM: Qwen3 4B Q4_K_M, Ollama 서버를 `CUDA_VISIBLE_DEVICES=-1`, `OLLAMA_VULKAN=0`, BELOW_NORMAL로 실행(`scripts/ollama_cpu.ps1`, 시작프로그램 등록). 요청 옵션 **num_thread=1**.

## 11.3 다른 프로세스 영향 측정 (num_thread별)

같은 입력(1440×1080 → 640, 300장, warm-up 20 제외)으로 baseline과 LLM 생성 중을 차례로 측정.

| num_thread | baseline p95 | LLM 중 p95 | 증가 | 판정 | 생성 속도 |
| --- | --- | --- | --- | --- | --- |
| 4 | 42.6 ms | 89.8 ms | +110.7% | 불합격 | 11.5 tok/s |
| 2 | 43.0 ms | 57.3 ms | +33.3% | 불합격 | 8.3 tok/s |
| 1 | 43.5 ms | 47.9 ms | +10.1% | 합격 | 5.1 tok/s (600토큰 124초) |

증가 원인은 스케줄링 우선순위가 아니라 CPU 자원(메모리 대역폭·클럭) 경합으로 본다. Ollama는 이미 BELOW_NORMAL이다. 절대 지연은 num_thread=4에서도 300 ms 기준 안이지만, 상대 기준(20%)을 지키기 위해 1로 고정한다. 리포트는 시연 시간이 아닐 때 배치로 생성한다. num_thread 4·2의 원시 측정 파일은 num_thread=1 측정으로 덮어써져 위 표의 값만 남았다.

## 설계서 반영 필요 (12장 기준 변경 규칙)

1. 11.1 메모리 절감: "AMP 적용" → "fp32 (AMP는 GTX 16 시리즈에서 NaN)". 기준 수치(VRAM 3.5GB, 12시간)는 그대로.
2. 3장 LLM: `num_thread=1` 명시, `OLLAMA_VULKAN=0` 추가(Vulkan 백엔드가 켜져 있으면 CUDA를 숨겨도 GPU를 쓸 수 있다).
3. 11.2 상주 VRAM은 torch reserved 기준 측정값이다. CUDA context(약 300 MiB)를 더한 프로세스 VRAM은 2시간 연속 운영 때 nvidia-smi로 함께 기록한다.
