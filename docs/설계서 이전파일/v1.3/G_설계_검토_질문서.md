# [4차 기술 검토 질문서] 비전 AI + 환경 판정 파일럿 설계서 (v1.3)

**문서 대상:** 비전 AI + 환경 판정 파일럿 시스템 설계서 (`비전 AI + 환경 판정 파일럿 시스템 설계서_4.md`)  
**검토 목적:** v1.3에서 추가된 Transactional Outbox, Claim/Lease 메커니즘, 수동 ACK, 감사 통제 로직과 기존 DB 스키마(5장) 간의 불일치 및 운영 엣지 케이스 검증

---

## 1. 본문(1~4장)과 DB 스키마(5장) 간의 불일치 (Critical)

### Q1. v1.3 신규 테이블 및 컬럼의 5장 스키마 누락
* **현황:** 1~4장에서는 v1.3 변경 사항으로 다음과 같은 핵심 테이블과 컬럼을 새롭게 도입했습니다.
  * **신규 테이블:** `outbox_event` (3장, 4.1-1), `metric_catalog` (4.2), `message_quarantine` (4.2), `mqtt_message_conflict` (4.2)
  * **신규/변경 컬럼:** `inspection_job`의 `attempt_no`, `lease_until`, `capture_started_at`, `error_code` (4.1-4~5) / `inspection`의 수동 재판정 감사 컬럼(작업자명, 사유, 시각, 이전 판정 ID) 및 **`status` 컬럼 제거** (4.1-9, 상태 다이어그램)
* **의문점:** 5장 DB 스키마 표와 하단 제약 조건 설명에는 **위 신규 테이블들이 전혀 반영되어 있지 않고, `inspection` 테이블에 여전히 `status` 컬럼과 `status <> 'DONE'` CHECK 제약 조건이 남아 있습니다.** 실제 DDL 작성 전 5장 스키마와 제약 조건을 v1.3 본문 기준으로 전면 동기화해야 하지 않을까요?

### Q2. `product.route_version` 도입에 따른 마스터 스키마 불일치
* **현황:** 1장 개요 표에서 생산 시뮬레이터가 `product_id`, Lot, 교대조, **경로 버전**을 발급한다고 명시했습니다.
* **의문점:** 5장 스키마에는 `route`, `route_step`에 `route_id`만 있고 버전 관리 컬럼(`route_version`)이 없으며, `product` 테이블 역시 `route_id`만 존재합니다. 경로 버전을 관리할 계획이라면 `route` 복합키(`route_id, route_version`) 설계가 필요하며, 파일럿 범위에서 과도하다면 1장의 표현을 `route_id`로 통일하는 것이 안전합니다.

---

## 2. 분산 처리 및 동시성(Concurrency) 엣지 케이스

### Q3. `inspection_job` Claim 및 Lease 만료 시 파일·상태 충돌
* **현황:** 4.1-4절에서 P2가 `SELECT ... FOR UPDATE SKIP LOCKED`로 Job을 Claim하고 `attempt_no`와 `lease_until`을 설정하며, 이후 모든 갱신은 `WHERE job_id = ? AND attempt_no = ?` 조건으로 수행한다고 했습니다.
* **의문점:**
  1. `lease_until`이 만료되어 다른 워커(또는 재시작된 워커)가 `attempt_no = 2`로 Job을 다시 가져간 상황에서, **이전 워커(`attempt_no = 1`)가 지연 끝에 캡처를 완료하고 `{job_id}.{token1}.tmp`를 `{job_id}.png`로 rename**할 수 있습니다.
  2. 4.1-7절에서는 *“확정 파일이 이미 있으면 덮어쓰지 않고 재사용한다”*고 했는데, 만약 이전 워커가 늦게 rename한 파일이 손상되었거나 품질 검사 전 상태라면 새 워커가 이를 검증 없이 재사용할 위험이 있습니다. **파일 rename 전 또는 직후에도 `attempt_no` 유효성을 DB에서 확인한 뒤 확정 처리**하는 순서가 필요하지 않을까요?

### Q4. P2(Vision Worker)의 단일 GPU(VRAM 4GB) 환경에서 다중 워커 Claim 구조의 실효성
* **현황:** 3장 자원 원칙에서 GPU(VRAM 4GB)는 P2의 RT-DETR 추론이 단일 점유한다고 했고, 프로세스마다 lock 파일을 두어 중복 실행을 막는다고 했습니다.
* **의문점:** P2 프로세스가 1개만 실행된다면 `SKIP LOCKED`를 통한 다중 워커 경합보다는 **프로세스 재시작 시 미완료 Job 회수(`lease_until < now()`)**가 주된 목적일 것입니다. 만약 P2 내부에서 스레드를 여러 개 띄워 동시 추론을 하려는 의도라면 **4GB VRAM에서 RT-DETR 모델 인스턴스 중복 로드 또는 추론 배치 충돌로 CUDA OOM이 발생**할 수 있으므로, P2의 동시 처리(Concurrency) 수준을 `1`로 제한하는 규칙을 명시해야 하지 않을까요?

---

## 3. 데이터 파이프라인 및 Feature 정합성

### Q5. Feature 시간 기준 강화(v1.3)에 따른 `product_process.out_ts` 및 `product_alert` 정합성
* **현황:** 1장 Feature 시간 기준(v1.3)에서 *“센서값의 발생 시각과 수신 시각이 모두 cutoff 이전인 데이터만 사용”*하도록 강화했고, 4.3-1절에서는 `cutoff`를 *“최초 검사의 `captured_at`”*으로 정의했습니다.
* **의문점:**
  1. 4.2절에서 Alert 태깅(`product_alert`)은 `in_ts < alert.end_ts AND out_ts > alert.start_ts` 조건으로 계산하는데, `product_alert` 정보 자체를 CatBoost의 Feature로 사용할 경우 **검사 시점(`captured_at`) 이후에 발생한 Alert 구간이 Feature에 유입(Data Leakage)**될 수 있습니다. Alert 기반 Feature를 쓴다면 Alert 역시 `start_ts <= cutoff_ts` 조건으로 잘라야 하지 않을까요?
  2. 3차 검토에서 제기된 **`MISSED` 제품(즉, `captured_at`이 NULL인 제품)의 `cutoff_ts` 대체 기준**이 v1.3 본문(4.3-1)에 아직 반영되지 않았습니다. `MISSED` 제품은 배치 분석 대상에서 제외할지, `dwell_end_ts`를 `cutoff_ts`로 쓸지 확정이 필요합니다.

### Q6. `message_quarantine` 격리 메시지의 배치/시연 영향
* **현황:** 4.2절에서 `event_ts`가 수신 시각(`received_ts`)과 10분 이상 어긋나면 `message_quarantine`으로 격리한다고 했습니다.
* **의문점:** 7장의 합성 시연 데이터셋(A/B)을 시뮬레이터로 빠르게 재생(예: 과거 1개월 치 데이터를 몇 분 만에 고속 발행)하여 시연할 경우, 시뮬레이터가 생성한 과거의 `event_ts`와 현재 PC의 `received_ts` 사이에 10분 이상의 차이가 발생해 **모든 시연 데이터가 `message_quarantine`으로 격리될 위험**이 있습니다. 합성 데이터셋 고속 적재 시에는 시계 오차 검사를 우회하거나, 시뮬레이터가 현재 시각 기준으로 동작하는지 기준이 필요합니다.

---

## 4. 문서 및 운영 관리 정합성

### Q7. 문서 내 버전 표기 및 검토 반영 내역(10장, 14장) 누락
* **현황:** 문서 전체에 v1.3 항목들이 반영되어 있으나, 10장(v1.1), 11·12·13장(v1.2), 14장(2차 검토 반영 내역)까지만 기록되어 있고 **3차 검토 반영 내역(v1.3) 섹션이 누락**되어 있습니다.
* **의문점:** 팀 내 설계 이력 추적을 위해 15장(또는 14장 통합)에 3차 검토 반영 내역을 추가하고, 5장 스키마 및 11~12장 검수 기준에 v1.3에서 추가된 **Outbox 발행 지연/누락 검증, `message_quarantine` 및 `IMAGE_INVALID` 처리 검증 항목**을 반영하는 것이 좋겠습니다.

---

## 💡 검토 요약 및 권장 조치

v1.3 설계서는 **Transactional Outbox, Lease 기반 Job Claim, 수동 ACK, 데이터 품질 격리(`metric_catalog`, `message_quarantine`)**까지 도입되어 파일럿을 넘어 상용 수준에 가까운 견고한 데이터 파이프라인 구조를 갖추었습니다.

구현에 바로 착수하기 전, 다음 3가지만 정리하시면 문서와 실제 구현 코드 간의 괴리를 완벽히 없앨 수 있습니다.

1. **5장 DB 스키마 동기화 (Q1, Q2):** v1.3에서 추가된 `outbox_event`, `metric_catalog`, `message_quarantine`, `inspection_job` Lease 컬럼, `inspection` 감사 컬럼을 스키마 표에 반영하고 `inspection.status` 잔재 제거
2. **시연 데이터 고속 발행 시 시계 오차 격리 예외 처리 (Q6):** 시연 데이터셋(A/B) 적재 시 `event_ts`와 `received_ts` 10분 차이 격리 규칙이 오작동하지 않도록 조건 명시
3. **GPU 단일 워커 동시성 제한(Concurrency=1) 및 `MISSED` 제품 `cutoff_ts` 기준 확정 (Q4, Q5)**