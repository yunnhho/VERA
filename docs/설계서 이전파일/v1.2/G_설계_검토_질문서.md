# \[3차 기술 검토 질문서\] 비전 AI + 환경 판정 파일럿 설계서 (v1.2)

**문서 대상:** 비전 AI + 환경 판정 파일럿 시스템 설계서 (v1.2)

**검토 목적:** 상태 전이 및 스키마 일관성, 배치/LLM 추적성, Phase 0 PoC 및 검수 기준 실무 점검

## 1. 데이터 플로우 및 상태 전이 모순

### Q1. `inspection` 테이블의 `status`와 `inspection_job.state` 정의 불일치

* **현황:** 4.1절 다이어그램에서 `inspection`은 \*“`status = DONE`일 때만 값이 있음”\*이라고 되어 있으나, 5장 스키마 표에서는 `inspection_job`에 `state`가 있고 `inspection`에도 `status` 컬럼이 함께 표기되어 있습니다.

* **의문점:** `inspection`의 `status`가 무엇을 의미하는지(예: `DONE` 고정인지, 수동 재판정 완료 상태인지)와 `inspection_job.state`(`DONE`)와의 관계가 명확하지 않습니다. 판정 결과 레코드(`inspection`)는 `inspection_job.state == 'DONE'`이 된 이후에만 생성되는 것인지, 아니면 `REVIEW` 상태일 때 `inspection` 행을 먼저 만들고 `method=MANUAL`로 새 행을 추가하는 것인지 기준이 필요합니다.

### Q2. 재판정(`method=MANUAL`) 시 `is_final` 교체 기준과 이력 추적

* **현황:** 4.1절에서 `is_final`은 \*“제품당 1건. 새 판정이 생기면 한 트랜잭션에서 교체”\*한다고 되어 있습니다.

* **의문점:** AI 1차 판정이 `OK` 또는 `NG`로 나온 제품에 대해서도 운영자가 수동 재판정을 내릴 수 있는지, 아니면 `result = 'REVIEW'`인 건만 수동 재판정 대상으로 제한하는지 규칙이 필요합니다. 또한 기존 `is_final = true` 행을 `false`로 바꾸고 새 행(`method=MANUAL, is_final=true`)을 넣을 때, 누가·언제·어떤 사유로 재판정했는지에 대한 감사(Audit) 컬럼(수정자/사유/시각)이 스키마에 누락되어 있습니다.

### Q3. `product_process`의 `in_ts`, `out_ts`와 `status(IN_PROGRESS/DONE)` 갱신 주체

* **현황:** 3장 아키텍처에서 생산 시뮬레이터가 `product`와 `product_process`를 직접 커밋한 뒤 MQTT로 공정 이동/검사 도착 이벤트를 발행하고, P1 Ingestor가 MQTT 메시지를 구독해 DB에 적재합니다.

* **의문점:** `product_process`의 `out_ts`나 `status`(`IN_PROGRESS` → `DONE`)가 **생산 시뮬레이터가 DB에 직접 업데이트**하는 것인지, **P1 Ingestor가 MQTT 공정 이동 이벤트를 받아 업데이트**하는 것인지 역할이 겹치거나 모호합니다. 두 주체가 동시에 같은 `product_process` 행을 수정할 경우 락 경합이나 상태 역전 가능성이 없는지 확인이 필요합니다.

## 2. 분석 경로 및 스키마 정합성

### Q4. Feature Snapshot의 `cutoff_ts` 기준과 `MISSED` / `REVIEW` 제품 처리

* **현황:** 4.3-1절에서 Feature Snapshot의 `cutoff`를 \*“최초 검사의 `captured_at`”\*으로 정의했습니다.

* **의문점:** 검사가 `MISSED` 되어 `captured_at`이 없는 제품이나, `REVIEW` 상태에서 수동 재판정 이후 배치 분석이 도는 경우 `cutoff_ts`를 어떻게 잡을 것인지 기준이 없습니다. `captured_at`이 없으면 `dwell_end_ts` 또는 `product_process`의 마지막 `out_ts`를 fallback으로 쓸 것인지 명확히 해야 합니다.

### Q5. `report` 테이블과 `feature_snapshot` / `job_run` 간 참조 누락

* **현황:** 5장 DB 스키마에서 `prediction`은 `model_id`와 `snapshot_id`를 참조하지만, `report` 테이블은 `dataset_id, 기간, model_id, body, validation_status`만 표기되어 있습니다.

* **의문점:** 리포트가 어떤 `job_run_id` 또는 `snapshot_id`(혹은 분석 대상 기간/모델 조합)로부터 생성되었는지 추적할 수 있어야 12장 검수 기준(리포트 20건 검증, 재현성·추적성 확인)을 만족하기 쉽습니다. `report` 테이블에도 `job_run_id` 및 `source_snapshot_ids`(또는 집계 기준 메타데이터)를 포함할 계획인가요?

### Q6. CatBoost 분할 기준(시간 순서 + Lot 비분리)의 현실성

* **현황:** 4.3-2절에서 데이터셋 B를 \*“시간 순서로 train/val/test로 나누되 같은 Lot이 두 구간에 걸치지 않게 한다”\*고 했습니다.

* **의문점:** 시뮬레이션에서 특정 Lot이 장시간에 걸쳐 연속 생산되거나, 시나리오 B의 주입 조건(예: 특정 공급업체 Lot)이 특정 기간에 몰려 있을 경우, **‘엄격한 시간 순서 분할’과 ‘동일 Lot 비분리’ 조건을 동시에 만족시키면 train/val/test 비율(예: 7:1.5:1.5)이 크게 깨지거나 특정 구간에 양성(NG) 샘플이 편중**될 수 있습니다. 분할 비율과 경계 조정 규칙이 필요합니다.

## 3. Phase 0 PoC 및 검수 기준의 실무적 디테일

### Q7. `OLLAMA_NUM_GPU` vs `CUDA_VISIBLE_DEVICES` / `num_gpu: 0` 동작 불일치 가능성

* **현황:** 3장과 11.3절에서 Ollama를 CPU 전용으로 쓰기 위해 `CUDA_VISIBLE_DEVICES`로 GPU를 숨기거나 `num_gpu: 0`을 쓰고, Phase 0에서 실측하겠다고 했습니다.

* **의문점:** Ollama 서버가 이미 띄워진 상태에서 요청마다 `num_gpu: 0`을 넘기는 방식과, 서버 환경변수(`CUDA_VISIBLE_DEVICES=""` 또는 `OLLAMA_NUM_GPU=0`)로 서버 자체를 CPU 모드로 띄우는 방식은 메모리 점유 패턴이 다릅니다. P2(RT-DETR)가 GPU를 점유한 상태에서 `CUDA_VISIBLE_DEVICES=""`로 Ollama 서버를 별도 실행하는 구조로 통일하는 것이 안전하지 않을까요?

### Q8. 12장 검수 기준의 수치·조건 간 일관성

* **현황:** 12장 검수 기준에서 검사 이벤트 처리는 \*“2시간 운영(제품 약 5초 간격) 중 `inspection_job` DONE 비율 99% 이상”\*으로 되어 있고, 비전 성능은 \*“NG Recall 0.90 이상, Precision 0.80 이상, class별 AP50 0.60 이상”\*으로 되어 있습니다.

* **의문점:**

  1. 5초 간격으로 2시간 운영하면 약 1,440개 제품이 생성되는데, `MISSED`나 `FAILED`가 발생했을 때 \*“100% 기록”\*과 \*“DONE 비율 99% 이상”\*을 동시에 검증하려면 시뮬레이터가 의도적으로 지연/누락을 유발하는 테스트 케이스가 별도로 필요한지 확인이 필요합니다.

  2. 실물 더미 결함 샘플을 직접 제작해 촬영하는 파일럿 환경에서 `class별 AP50 0.60 이상`은 샘플 수와 촬영 환경에 따라 초반에 과도한 기준이 될 수 있습니다. 8장·9장 내용처럼 **Phase 0 및 샘플 확정 이후 최종 수치 확정**이 반드시 선행되어야 합니다.

## 💡 검토 요약

v1.2는 **“무엇을 막고, 어떻게 추적하며, 어떤 기준으로 통과/전환할 것인가”**가 매우 명확해졌습니다. 구현 직전에 다음 세 가지만 정리하시면 안정적으로 Phase 0 및 개발 단계로 진입하실 수 있습니다.

1. **상태 컬럼 및 갱신 주체 명확화 (Q1, Q3):** `inspection.status`와 `inspection_job.state` 역할 분리, `product_process` 단일 갱신 주체 확정

2. **감사·추적 컬럼 보완 (Q2, Q5):** 수동 재판정 감사 로그(`operator`, `reason`, `reviewed_at`)와 `report` 테이블의 `job_run_id` 연결

3. **Phase 0 실행 방식 통일 (Q7, Q8):** Ollama 서버 단위 CPU 격리(`CUDA_VISIBLE_DEVICES=""`) 확정 및 실측 후 검수 임계치 승인