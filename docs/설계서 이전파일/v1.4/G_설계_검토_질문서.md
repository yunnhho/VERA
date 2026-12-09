# \[5차 기술 검토 질문서\] 비전 AI + 환경 판정 파일럿 설계서 (v1.4)

**문서 대상:** 비전 AI + 환경 판정 파일럿 시스템 설계서 (`비전 AI + 환경 판정 파일럿 시스템 설계서_5.md`)

**검토 목적:** v1.4에서 추가된 DB 권한 회수(Append-Only), 직접 일괄 적재 경로, 프로세스 우선순위 및 복구 시퀀스의 실제 구현·운영 엣지 케이스 검증

## 1. DB 스키마 및 권한 제약(Append-Only)의 구현 모순

### Q1. `inspection` 테이블의 `image_status` 업데이트와 감사 테이블 권한 회수 충돌

* **현황:** 5장 v1.4 추가 제약에서 감사 성격의 테이블(`inspection`의 MANUAL 행 등)은 애플리케이션 계정에서 `UPDATE`와 `DELETE` 권한을 회수해 추가만 가능하게 한다고 했습니다.

* **의문점:** PostgreSQL의 테이블 단위 권한(`REVOKE UPDATE ON inspection`)을 회수하면, 4.1-11절에서 점검 Job이 파일 누락·변조를 발견했을 때 수행하는 **`inspection.image_status = MISSING / CORRUPT` 업데이트가 불가능**해집니다. 컬럼 단위 권한(`GRANT UPDATE (image_status) ON inspection`)을 쓰거나, `inspection_audit_log` 별도 테이블로 분리해야 하지 않을까요?

### Q2. `sensor_reading` / `process_param`의 복합 FK와 이력 데이터 직접 적재 충돌

* **현황:** 5장 제약 조건에서 `sensor_reading`과 `process_param`은 `(msg_id, dataset_id) -> mqtt_message(msg_id, dataset_id)` 복합 FK를 강제합니다. 한편 4.2절 v1.4 규칙에서는 합성 이력 데이터셋 A/B를 MQTT를 거치지 않고 DB에 직접 일괄 적재한다고 했습니다.

* **의문점:** 합성 이력 데이터셋 A/B를 생성기가 DB에 직접 적재할 때도 **반드시 `mqtt_message` 테이블에 더미 원본 메시지를 먼저 생성해야만 `sensor_reading`과 `process_param`에 적재가 가능**한 구조입니다. 수십만 건의 시계열 이력 데이터를 적재할 때 불필요한 JSONB `mqtt_message` 생성 부하를 감수하고 동일 구조를 유지할 것인지, 아니면 생성기에서 더미 `mqtt_message`까지 일괄 생성하도록 명시할 것인지 확인이 필요합니다.

## 2. 운영 시퀀스 및 복구 자동화 엣지 케이스

### Q3. PC 재기동 복구 순서(3장)와 프로세스 감독 루프 간의 타이밍 충돌

* **현황:** 3장 v1.4 운영 규칙에서 PC 재기동 시 `PostgreSQL → Mosquitto → P1 → P2(만료된 lease 회수) → 생산 시뮬레이터(Outbox 재발행) → P3 → P4·P5` 순서로 띄우고, 모두 뜬 뒤 정합성 점검 Job을 한 번 실행한다고 했습니다.

* **의문점:**

  1. P2가 먼저 뜨고 생산 시뮬레이터가 나중에 뜨는 것은 안전하지만, **만약 직전 종료 시점에 `dwell_end_ts`가 아직 남아 있던 Job을 P2가 재기동 직후 회수해 캡처하려 할 때, 아직 카메라 하드웨어 초기화가 완료되지 않았거나 조명/설비 시뮬레이터 상태가 준비되지 않은 상태**라면 불필요한 `CAM_TIMEOUT`이나 `FAILED_RETRYABLE`이 발생할 수 있습니다.

  2. 실행 스크립트가 각 프로세스의 "기동 완료(Ready)" 상태를 어떻게 판별해 다음 프로세스를 띄울 것인지(`process_heartbeat` 최초 갱신 대기 등) 기준이 필요합니다.

### Q4. `product_process`의 `out_ts` 갱신과 시뮬레이터 중단 시 잔여 `IN_PROGRESS` 처리

* **현황:** 4.1-1절에서 `product_process`는 생산 시뮬레이터만 기록·갱신하고, 5장 제약 조건에서는 제품당 진행 중 공정은 1건(`UNIQUE(product_id) WHERE status = 'IN_PROGRESS'`)입니다.

* **의문점:** 생산 시뮬레이터가 강제 종료되었다가 재기동될 때, 메모리상에 들고 있던 진행 중 제품(`IN_PROGRESS`)의 상태가 유실되면 **DB에는 영원히 `status = 'IN_PROGRESS'`, `out_ts = NULL`로 남는 고아 공정 이력**이 생길 수 있습니다. 재기동 시 시뮬레이터가 DB에서 `status = 'IN_PROGRESS'`인 미완료 제품을 조회해 이어서 처리하거나 만료(`ABORTED` 등) 처리하는 복구 로직이 필요하지 않을까요?

## 3. 분석 및 ML 파이프라인 세부 검증

### Q5. `feature_snapshot` 대상 제품 범위 (`MISSED` / `FAILED_FINAL` 포함 여부)

* **현황:** 4.3-2절에서 학습 라벨은 최종 판정(`is_final`)이 있는 제품만 쓰고 `MISSED`, `FAILED_FINAL`, `REVIEW` 대기 제품은 제외한다고 했고, 4.3-1절에서 `cutoff`는 최초 검사의 `captured_at`이라고 했습니다.

* **의문점:** 배치 분석의 `Feature Snapshot` 생성 Job은 **모든 `product`를 대상으로 도는지, 아니면 `captured_at`이 존재하는(`inspection` 레코드가 있는) 제품만 대상으로 도는지** 명확히 해야 합니다. 만약 모든 제품을 대상으로 돌린다면 `captured_at`이 없는 `MISSED` 제품에서 `cutoff_ts`가 NULL이 되어 SQL 시간 비교(`<= cutoff`)가 모두 UNKNOWN(탈락) 처리됩니다.

### Q6. `model_registry` 불변 제약과 평가 결과(`test` 지표) 기록 시점의 충돌

* **현황:** 4.3-8절과 5장 제약 조건에서 `model_registry`는 추가(`INSERT`)만 가능하고 수정(`UPDATE`)할 수 없도록 권한을 회수하거나 트리거로 막는다고 했습니다.

* **의문점:** 모델 학습 후 `model_registry`에 레코드를 먼저 등록한 뒤, `val` 및 `test` 세트 평가를 수행해 평가 결과를 기록하는 흐름이라면 **`UPDATE` 불가 제약 때문에 레코드를 수정할 수 없습니다.** 학습과 `val`/`test` 평가를 모두 완료한 시점에 단일 `INSERT`로 한 번에 등록하거나, 평가 결과를 별도 테이블(`model_evaluation`)로 분리해야 합니다.

## 4. 문서 정합성 (최종 정리용)

### Q7. 12장 검수 기준 표의 오탈자 및 표기 정리

* **현황:** 12장 검수 기준 표의 `분석 | 패턴 검출 (기능 검증)` 행에서 측정 정의 열이 *“test 전체의 평균 | SHAP”*처럼 파이프(`|`) 기호로 인해 마크다운 표 열이 밀려 있습니다(`|SHAP|` 절댓값 기호가 마크다운 테이블 구분자로 파싱됨).

* **의문점:** 문서 렌더링 시 표가 깨지는 것을 방지하기 위해 `\|SHAP\|` 또는 `abs(SHAP)`로 이스케이프 처리하는 것이 좋습니다.

## 💡 종합 평가

v1.4 설계서는 파일럿 수준을 넘어 **실제 양산 라인 확장을 염두에 둔 데이터 엔지니어링 교과서 수준의 완성도**를 갖추었습니다.

위 5차 질문서의 **Q1(`inspection` 권한 회수 범위)**, **Q4(시뮬레이터 재기동 시 `IN_PROGRESS` 복구)**, **Q5(Feature Snapshot 생성 대상 필터링)**, **Q6(`model_registry` 단일 INSERT 시점)** 네 가지만 반영하시면 더 이상의 설계 검토 없이 즉시 **Phase 0 PoC 및 DB DDL 구현**에 착수하셔도 무방합니다.