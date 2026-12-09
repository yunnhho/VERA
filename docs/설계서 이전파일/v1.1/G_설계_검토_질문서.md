# \[2차 기술 검토 질문서\] 비전 AI + 환경 판정 파일럿 설계서 (v1.1)

**문서 대상:** 비전 AI + 환경 판정 파일럿 시스템 설계서 (v1.1)

**검토 목적:** 프로세스 간 동기화, 4GB VRAM 런타임 충돌, DB 스키마 세부 누락 지점 점검

## 1. 프로세스 간 동기화 및 데이터 정합성

### Q1. `inspect_arrived` 이벤트 수신 시 DB 트랜잭션 경합 (Race Condition)

* **현황:** 4.1절에서 생산 시뮬레이터가 제품을 생성하며 `product`와 `product_process`에 기록하고, 검사 위치 도착 시 MQTT로 `inspect_arrived` 이벤트를 발행해 P2(Vision Worker)가 캡처 후 `inspection` 테이블에 적재합니다.

* **의문점:** 생산 시뮬레이터가 DB에 `product`를 INSERT하고 커밋하기 직전(또는 MQTT를 통해 P1 Ingestor가 DB에 적재하는 도중)에 P2가 `inspect_arrived`를 먼저 수신하면, **`inspection` 테이블 적재 시 `product_id` 외래 키(FK) 제약 조건 위반 에러**가 발생할 수 있습니다. 생산 시뮬레이터가 DB에 직접 쓰는지(Direct DB Write), 아니면 MQTT를 거쳐 P1이 쓰는지 명확히 하고, P2의 재시도(Retry) 또는 대기 로직이 고려되어 있나요?

### Q2. 재검사(`REVIEW`) 발생 시 시계열 데이터(`product_process`) 처리 기준

* **현황:** 4.1절에서 임계값 근처의 score는 `REVIEW`(재검 대상)로 분류하고, 재검사 결과는 새 행으로 저장하며 `is_final`로 대표 결과를 지정한다고 했습니다.

* **의문점:** 재검사가 이루어질 때 ① 기존 촬영 이미지를 사람이/다른 임계값으로 재판정하는 것인지, ② 물리적으로 제품을 다시 카메라로 촬영하는 것인지에 따라 `product_process`의 `out_ts`(배출 시각)와 Feature 집계 구간이 달라집니다. 재검사 시점의 센서/공정 데이터까지 Feature에 포함할 것인지, 최초 검사 시점(`in_ts ~ 최초 out_ts`)으로 고정할 것인지 기준이 필요합니다.

## 2. 하드웨어 제약(VRAM 4GB / RAM 16GB) 및 런타임 충돌

### Q3. Ollama LLM 로드/언로드(`keep_alive=0`)와 P2(RT-DETR) 간의 VRAM 충돌

* **현황:** 3장에서 GPU(VRAM 4GB)에는 P2의 RT-DETR만 상주시키고, LLM은 리포트 생성 시에만 로드 후 해제(`keep_alive=0`)하거나 CPU로 실행한다고 명시했습니다.

* **의문점:** Ollama는 기본적으로 가용 VRAM을 먼저 탐색해 모델을 GPU에 올리려 시도합니다. 만약 P2(RT-DETR)가 약 1.5~2GB의 VRAM을 점유한 상태에서 P3(Batch Worker)가 리포트 생성을 위해 Ollama를 호출하면, **Ollama가 남은 2GB VRAM에 Qwen3 4B(4-bit, 약 2.5~3GB 필요)를 올리려다 CUDA OOM(Out of Memory)을 일으키며 P2 추론 프로세스까지 뻗어버릴 위험**이 있습니다. 아예 `OLLAMA_NUM_GPU=0` 환경변수로 LLM을 **CPU 전용으로 강제 격리**할 계획인가요, 아니면 동적 전환 로직을 두실 건가요?

### Q4. 더미 결함 데이터셋(비전)과 합성 데이터셋(A/B) 간의 논리적 괴리

* **현황:** 9장 미결정 사항 1번에서 실제 결함 데이터가 없어 외부 더미 결함 데이터셋(예: 금속 스크래치, PCB 불량 등)을 확보해 RT-DETR을 학습한다고 했습니다.

* **의문점:** 4.1절 실시간 경로에서 카메라로 촬영하는 대상이 **실제 사내에 있는 임의의 샘플 물체(또는 모니터에 띄운 더미 이미지)**일 텐데, 외부 더미 데이터셋으로 학습한 RT-DETR이 실시간 웹캠 영상에서 의미 있는 결함(OK/NG)을 검출할 수 있을까요? 시연 시 **실시간 카메라는 "더미 결함 이미지를 인쇄하거나 모니터에 띄워 비추는 방식"으로 시연할 계획**인지 확인이 필요합니다.

## 3. DB 스키마 및 분석 파이프라인 세부 사항

### Q5. `alert` 테이블과 `product` 테이블 간의 매핑 컬럼 누락

* **현황:** 4.2절에서 *“환경 이상은 제품 NG로 판정하지 않고 Alert로만 기록하며, Alert 구간에 해당 설비를 지난 제품에 태그를 붙인다”*고 했습니다.

* **의문점:** 5장 DB 스키마를 보면 `alert` 테이블(`dataset_id, equipment_id, start_ts, end_ts, rule, metric`)은 정의되어 있으나, **특정 제품에 "Alert 태그가 붙었다"는 사실을 저장하는 컬럼이나 매핑 테이블(`product_alert` 등)이 스키마에 없습니다.** Streamlit 화면이나 배치 Feature 생성 시 매번 `product_process`와 `alert` 테이블을 시간 범위(`BETWEEN start_ts AND end_ts`)로 조인해 태그를 동적 계산할 계획인가요?

### Q6. `dataset_id`의 비전 테이블(`inspection`, `defect`) 적용 누락

* **현황:** 5장에서 *"`dataset_id`는 사실(fact) 테이블에만 둔다"*고 명시했으나, 정작 스키마 표를 보면 `product`, `sensor_reading`, `process_param`, `alert`에는 `dataset_id`가 표기되어 있고 **`inspection` 테이블에는 `dataset_id`가 빠져 있습니다.**

* **의문점:** 합성 이력 데이터셋(A/B)도 검사 결과(`inspection`, `defect`)를 함께 생성해 DB에 적재해야 CatBoost 학습과 시연이 가능합니다. `product` 테이블을 조인해서 구분할 수도 있지만, 조회 성능과 일관성을 위해 `inspection` 테이블에도 `dataset_id`를 명시적으로 포함해야 하지 않을까요?

### Q7. `threshold_config` 변경 이력 적용 시점 기준

* **현황:** 4.1절과 5장에서 결함 class별 임계값을 `threshold_config` 테이블에서 적용 시작 시각과 함께 관리한다고 했습니다.

* **의문점:** 실시간 판정(P2) 시점에 현재 유효한 임계값을 매 프레임 DB에서 조회하면 I/O 오버헤드가 발생하고, 메모리에 캐싱하면 설정 테이블 변경 시 즉시 반영되지 않을 수 있습니다. 파일럿 수준에서는 **P4(FastAPI)를 통해 임계값을 수정할 때 P2에 리로드 신호를 주거나, 주기적(예: 10초)으로 캐시를 갱신**하는 방식 중 어느 쪽을 택할 계획인가요?

## 4. 라이선스 및 구축 일정 리스크

### Q8. HF Transformers 기반 RT-DETR 사전학습 가중치 라이선스 이슈

* **현황:** 6장에서 RT-DETR R18 코드는 Apache 2.0이지만 *“사전학습 가중치 라이선스는 별도 확인”*으로 남겨두었습니다.

* **의문점:** 바이두(Baidu)가 공개한 원본 RT-DETR 모델(`PekingU/rtdetr_r18vd` 등)은 Apache 2.0 라이선스이지만, 일부 파생 모델이나 백본 가중치는 비상업적(CC-BY-NC) 조건이 걸린 경우가 있습니다. 착수 전에 사용할 Hugging Face 모델 ID를 확정하고 가중치 라이선스 검증을 완료하는 것이 안전합니다.

## 💡 요약 및 우선 확인 사항

v1.1 설계서는 파일럿 시스템으로서 완성도와 현실성이 매우 높은 수준에 도달했습니다. 위 질문 중 특히 다음 세 가지를 구현 전에 확정하시면 개발 중 막히는 부분 없이 매끄럽게 파일럿을 완성하실 수 있을 것입니다.

1. **이벤트-DB 적재 타이밍 (Q1):** `inspect_arrived` 이벤트 처리 시 FK 제약 조건 오류 방지 방안

2. **Ollama CPU 격리 여부 (Q3):** 4GB VRAM 환경에서 RT-DETR과의 OOM 충돌 원천 차단

3. **`inspection` 테이블의 `dataset_id` 포함 (Q6):** 시연 데이터셋(A/B) 간 조회 일관성 확보