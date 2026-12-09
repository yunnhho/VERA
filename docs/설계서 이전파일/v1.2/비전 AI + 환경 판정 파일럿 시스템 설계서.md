# 비전 AI + 환경 판정 파일럿 시스템 설계서

Dec 8, 2026 · @yunnhho

## 1. 개요 및 결정 사항

카메라로 촬영한 제품의 **결함 종류·위치를 판정하는 비전 AI**와, **환경·공정·설비·자재 데이터를 판정·분석하는 AI**를 결합한 사내 파일럿이다. 샘플 데이터로 시연하며, 상업 사용이 가능한 라이선스의 오픈소스만 사용한다.

| 항목 | 결정 |
| --- | --- |
| 목표 수준 | 샘플(더미) 데이터 기반 사내 파일럿 (시연용) |
| 비전 출력 | 결함 종류 + 위치 (Object Detection, RT-DETR 유지) |
| 비전 시연 방식 | 실물 더미 결함 샘플을 직접 제작하고, 촬영한 사진으로 학습·시연 (v1.2) |
| 이미지 입력 | 실시간 카메라. 생산 시뮬레이터의 "검사 위치 도착" 이벤트로 자동 캡처 |
| 제품 식별 | 생산 시뮬레이터가 product\_id, Lot, 교대조, 공정 경로를 발급하고 **DB에 직접 커밋한 뒤 이벤트를 발행** (v1.2) |
| 재검사 | 같은 이미지를 다시 판정하는 것만 허용하고 물리적 재촬영은 하지 않음 (v1.2) |
| 환경 데이터 수집 | IoT 센서 (MQTT). 파일럿은 센서 시뮬레이터로 대체 |
| 데이터 범위 | 환경(온도·습도 등), 공정 파라미터, 자재·Lot·공급업체, 설비 상태, 생산 컨텍스트 |
| 백엔드 | Python (FastAPI). 언어는 하나로 통일하고 프로세스는 역할별로 분리 |
| 분석 | 룰/SPC + CatBoost + Isolation Forest + SHAP. SHAP 결과는 "예측 기여 요인 / 원인 후보"로 표현. 파일럿은 배치 분석만 구현 |
| LLM | Ollama 로컬, **CPU 전용** (v1.2) |
| UI | Streamlit |
| 실행 환경 | 사내 Windows PC: GeForce GTX 1650 Ti (VRAM 4GB), RAM 16GB. 확장 단계 사양은 미정이므로 장비에 따라 달라지는 값은 설정 파일로 분리 |
| 시연 데이터셋 | 2종(정상 분포 / 인과관계 주입) 모두 생성·시연 |
| 실시간 연동 연출 | 넣지 않음. 실시간 경로와 분석 경로는 분리 유지 |

## 2. 유사 시스템 조사 요약

- **환경 센서:** 온도·습도 외에 소음·진동·분진까지 수집해 검사 수준을 조절하는 사례가 있다. ([USPTO 11216935](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11216935))
- **불량 원인:** 최종 검사에서 걸린 불량은 앞 공정의 온도 변동, 설비 설정 오류, 원자재 편차에서 비롯되는 경우가 많다. ([Manufacturing Today](https://manufacturing-today.com/tech-brief/predictive-quality-early-defect-detection/))
- **공정 파라미터:** 실측값뿐 아니라 목표값 대비 편차와 범위 이탈 여부를 별도 feature로 쓴다. ([Oracle Adaptive Intelligent Apps](https://docs.oracle.com/cloud/latest/adaptive-intelligent-apps-mfg/AIMUG/T667475T667485.htm))
- **비전 데이터 관리:** 이미지와 함께 제품 식별정보, 생산 시점, 공정 단계, 검사 결과를 묶어 관리해야 한다. ([Alchera](https://www.alchera.ai/resource/blog/data-smart-factory-quality-inspection-vision-ai-data-pipeline-implementation))

**설계 원칙:** 모든 데이터는 `product_id`와 **공정 이력(설비별 투입·배출 시각)**으로 연결한다. 센서 데이터는 설비와 시간 기준으로 저장하고, 제품과는 `product_process`를 거쳐 연결한다. (v1.1)

## 3. 전체 아키텍처

```
[생산 시뮬레이터] --(1) product / product_process 직접 커밋--> PostgreSQL
                 --(2) 커밋 후 MQTT: 공정 이동 / 검사 도착 이벤트--> Mosquitto (persistence on)
[센서 시뮬레이터 A/B] --MQTT: 환경·공정·설비 측정값----------------------> Mosquitto
                                    |
      +-----------------------------+------------------------------+
      v                             v                              v
 P1 Ingestor                 P2 Vision Worker                P3 Batch Worker
 원본 메시지 저장 → 측정값 적재    검사 도착 이벤트 → inspection_job      APScheduler: Feature Snapshot
 룰/SPC 판정, Alert            → 캡처 → 저장 → RT-DETR(GPU)       → CatBoost / IF / SHAP
                             → OK/NG/REVIEW                  → Alert 태깅 → Ollama(CPU) 리포트
      |                             |                              |
      +--------------> PostgreSQL <-+---------> Local FS (이미지)
                           ^
        P4 FastAPI (조회·설정·수동 재판정 API)      P5 Streamlit (화면)
```

**Windows PC 배포**

- **프로세스 분리:** P1\~P5를 각각 별도 프로세스로 실행한다. 하나가 멈춰도 나머지는 계속 동작한다. 실행 스크립트가 꺼진 프로세스를 다시 띄우고, 각 프로세스는 `process_heartbeat`를 갱신해 UI에서 상태를 볼 수 있게 한다. 확장 시에는 Windows 서비스(NSSM 등)로 등록한다.
- **자원 원칙 (v1.2):** 프로세스를 분리해도 CPU·RAM·GPU는 자동으로 나뉘지 않으므로 다음 규칙을 둔다.
  - **GPU 단일 점유:** GPU는 P2의 RT-DETR 추론만 쓴다. 학습은 P2를 멈춘 상태(학습 모드)에서만 실행한다.
  - **LLM은 CPU 전용:** Ollama 서버 프로세스에서 `CUDA_VISIBLE_DEVICES`로 GPU를 숨기거나 요청 옵션 `num_gpu: 0`을 쓴다. 실제로 동작하는지는 Phase 0에서 확인한다. 스레드 수를 제한(`num_thread`)해 다른 프로세스의 CPU를 남긴다.
  - **DB 연결:** 프로세스마다 커넥션 풀 상한을 두고, Streamlit은 연결을 캐시해 재사용한다.
  - 수치 목표는 Phase 0 실측으로 확정한다. (11장)
- **설치:** PostgreSQL, Mosquitto, Ollama, Python을 네이티브로 설치하고 Docker는 쓰지 않는다.
- **장비 독립성:** device(cuda/cpu), 모델 크기, 배치 크기, 입력 해상도를 설정 파일로 분리한다. 확장 단계에서 사양이 바뀌어도 코드를 고치지 않고 대응할 수 있다.

## 4. 데이터 플로우

### 4.1 실시간 경로 (제품 1개 기준)

1. **제품 생성:** 생산 시뮬레이터가 제품을 생성하면서 `product_id`, Lot, 교대조, 경로(`route_id`)를 발급하고 `product`와 `product_process`에 **직접 커밋**한다. 커밋이 끝난 뒤에만 이벤트를 발행하므로 FK 경합이 생기지 않는다. 방어용으로 P2는 product를 찾지 못하면 짧게 재시도(최대 3회)한다.
2. **이벤트 수신:** 제품이 검사 위치에 도착하면 `inspect_arrived`(event\_id, product\_id, dwell 종료 시각)를 발행한다. P2는 영속 세션(clean session 해제)과 QoS 1로 구독한다. 이벤트를 받으면 `inspection_job`을 event\_id 기준으로 만들고(`ON CONFLICT DO NOTHING`), 이미 있는 이벤트면 무시한다.
3. **캡처·저장·추론:** 단계마다 `inspection_job.state`를 갱신한다. 이미지는 `{job_id}.png`로 임시 파일에 쓴 뒤 rename하고, sha256과 크기를 저장한다. RT-DETR이 결함 목록(class, bbox, score)을 추론한다.
4. **판정:** 결함 class별 임계값으로 OK/NG를 판정한다. 임계값 근처 score는 `REVIEW`로 분류한다. 임계값은 `threshold_config`에서 10초마다 캐시를 갱신하고, 검사 행에 `threshold_version`을 기록한다.
5. **장애 복구:** P2가 재시작하면 완료되지 않은 Job을 다시 확인한다. 검사 위치 체류 시간(dwell) 안이면 캡처를 다시 시도하고, 지났으면 `MISSED`로 기록한다. 재촬영은 하지 않는다. 누락 탐지 Job은 검사 도착 이력은 있는데 Job이 없는 제품을 찾아 기록한다.
6. **재판정:** REVIEW는 "AI 신뢰도 부족, 수동 판정 대기"를 뜻한다. 수동 재판정은 같은 이미지로 하고 새 행(`method=MANUAL`)으로 저장한다. Feature 집계 구간은 최초 투입\~배출로 고정한다.

"이벤트 하나에 한 번만 캡처한다"는 **설계 목표**이며 보장은 아니다. 장애 시 중복은 event\_id로 막고, 누락은 `MISSED`와 누락 탐지 Job으로 기록한다. (v1.2)

```
inspection_job (실행 상태)
RECEIVED → CAPTURED → STORED → INFERRED → DONE
   └──────────┴─────────┴──────────┴──→ FAILED  (retry_count < 3이면 실패한 단계부터 재시도)
RECEIVED 상태에서 dwell 종료 시각이 지남 → MISSED  (재촬영 없음)

inspection (판정 결과: status = DONE일 때만 값이 있음)
AI 판정 → OK | NG | REVIEW
REVIEW → 수동 재판정 (method = MANUAL, 같은 이미지) → OK | NG
is_final: 제품당 1건. 새 판정이 생기면 한 트랜잭션에서 교체
최종 판정이 없는 제품 → UI에 "미판정"으로 표시
```

### 4.2 센서 경로 (상시)

- 시뮬레이터가 publish하면 Ingestor가 subscribe해서 적재한다. Mosquitto는 `persistence true`로 운영하고, P1도 영속 세션으로 구독한다. (v1.2)
- Topic 규칙: `factory/{line}/{equipment}/{category}`. category는 `env`, `process`, `equipment`, `product`(제품 이벤트) 중 하나다.
- Payload 예시: `{"msg_id": "UUID", "ts": "...(UTC)", "metrics": {...}}`. msg\_id는 시뮬레이터 전체에서 유일한 UUID다.
- **2단계 적재 (v1.2):** 원본 메시지는 `mqtt_message`(msg\_id PK, payload\_hash)에 먼저 저장하고, 측정값은 `sensor_reading`에 metric별 행으로 펼쳐 `UNIQUE(msg_id, metric)`으로 저장한다. msg\_id가 같은데 hash가 다르면 충돌 로그를 남긴다. 발생 시각 `event_ts`와 수신 시각 `received_ts`를 구분한다.
- **룰/SPC:** 규격 한계(Spec)와 관리 한계(Control)를 분리한다. 관리 한계는 데이터셋 A로 산출한다. 환경 이상은 제품 NG로 판정하지 않고 `alert`로만 기록한다.
- **Alert 태깅 (v1.2):** P3가 `product_alert`에 매핑을 저장한다. 조건은 같은 설비에서 `in_ts < alert.end_ts AND out_ts > alert.start_ts`이며, Alert 전에 투입돼 Alert 중에 가공된 제품도 포함한다. 제품 하나에 Alert 여러 건이 연결될 수 있다. Alert 구간이 바뀌면 해당 Alert 단위로 지우고 다시 계산하며, `rule_version`과 `tagged_at`을 기록한다.

### 4.3 분석 경로 (배치)

1. **Feature Snapshot:** 제품별로 최초 `product_process`의 설비별 투입\~배출 구간에 해당하는 센서 통계(평균, 최대, 편차)를 구한다. 여기에 공정 파라미터 편차와 범위 이탈 여부, Lot/공급업체, 정비 후 경과 시간, 교대조를 더한다. cutoff는 최초 검사의 `captured_at`이며, 그 이후 데이터는 쓰지 않는다. Snapshot은 한 번 만들면 바꾸지 않고, 다시 만들면 새 `snapshot_id`로 저장한다. 늦게 도착한 데이터는 다음에 다시 만들 때만 반영된다.
2. **CatBoost:** 학습 대상은 NG 여부(이진 분류)다. 데이터셋 B를 시간 순서로 train/val/test로 나누되 같은 Lot이 두 구간에 걸치지 않게 한다. 지표는 PR-AUC, Recall, Precision, 혼동행렬을 본다.
3. **Isolation Forest:** 데이터셋 A로 학습한다. 임계값은 A에서 나온 이상 점수의 상위 백분위로 정한다.
4. **SHAP:** 예측 기여 요인 Top N을 산출하고 **원인 후보**로 표기한다. 대조군으로 라벨을 섞은 B로도 학습해 의미 있는 요인이 나오지 않는지 확인한다.
5. **Ollama 리포트 (v1.2):**
   - LLM은 JSON 형식으로만 출력한다. 숫자는 직접 쓰지 않고 필드 참조(`{feature.humidity.shap}` 등)로 출력하며, 실제 숫자는 렌더러가 DB 값으로 채운다.
   - 출력 후 Feature 이름이 허용 목록에 있는지, 남아 있는 숫자가 입력값과 일치하는지 자동 검증한다. 실패하면 LLM을 쓰지 않는 템플릿 리포트로 대체하고 `validation_status`에 기록한다.
   - 리포트 머리말에는 데이터셋, 분석 기간, 모델 버전, 실행 시각, "검증되지 않은 가설" 표시를 고정으로 넣는다. 예측값과 실제 검사 결과는 구분해 표시한다.
6. **실행 관리 (v1.2):** `job_run` 상태는 QUEUED → RUNNING → SUCCEEDED / FAILED / STALE이다. RUNNING 중에는 heartbeat를 갱신하고, 일정 시간 갱신이 없으면 STALE로 바꿔 잠금을 해제한다. 산출물은 run\_id별로 저장해 덮어쓰지 않으며, 재실행은 새 run으로 만든다.
7. **버전 추적 (v1.2):** 모델은 `model_registry`에 유형, 하이퍼파라미터, 학습 데이터셋 버전, `feature_version`(코드 git hash), run\_id를 남긴다. prediction은 model\_id와 snapshot\_id를 참조한다.
8. **범위:** 파일럿은 배치 분석만 구현한다. "배치와 실시간이 같은 Feature 함수를 쓴다"는 향후 확장 원칙이다.

## 5. DB 스키마 (핵심 테이블)

| 구분 | 테이블 | 주요 컬럼 |
| --- | --- | --- |
| 마스터 | `equipment`, `material_lot`, `supplier` | 데이터셋끼리 공유 (dataset\_id 없음) |
| 마스터 (v1.2 신규) | `route`, `route_step` | route\_id, step\_no, equipment\_id (계획 경로) |
| 생산 컨텍스트 | `product` | product\_id, dataset\_id, route\_id, lot\_id, line, shift, created\_at |
| 공정 이력 | `product_process` | process\_instance\_id(PK), product\_id, equipment\_id, step\_no, visit\_seq, status(IN\_PROGRESS/DONE), in\_ts, out\_ts (실제 이력) |
| 검사 작업 (v1.2 신규) | `inspection_job` | job\_id, event\_id(UNIQUE), product\_id, dataset\_id, state, retry\_count, error, dwell\_end\_ts, updated\_at |
| 비전 | `inspection` | inspection\_id, job\_id, product\_id, dataset\_id, method(AI/MANUAL), status, result(OK/NG/REVIEW), is\_final, image\_path, image\_sha256, image\_size, model\_id, threshold\_version, camera\_config\_id, captured\_at, inferred\_at |
| 비전 | `defect` | inspection\_id, class, bbox, score |
| 설정 | `threshold_config`, `camera_config` | version, 설정값, 적용 시작 시각, 변경 사유 |
| 원본 메시지 (v1.2 신규) | `mqtt_message` | msg\_id(PK), topic, payload(JSONB), payload\_hash, event\_ts, received\_ts |
| 시계열 | `sensor_reading` | msg\_id, metric, dataset\_id, equipment\_id, event\_ts, value. UNIQUE(msg\_id, metric) |
| 시계열 | `process_param` | msg\_id, param, dataset\_id, equipment\_id, event\_ts, set\_value, actual\_value. UNIQUE(msg\_id, param) |
| 설비 | `maintenance_log` | dataset\_id, equipment\_id, ts, type (v1.2: 데이터셋별 사실 데이터) |
| 판정 | `alert` | alert\_id, dataset\_id, equipment\_id, start\_ts, end\_ts, rule, rule\_version, metric |
| 판정 (v1.2 신규) | `product_alert` | product\_id, alert\_id, rule\_version, tagged\_at, job\_run\_id |
| 분석 | `feature_snapshot` | snapshot\_id, product\_id, feature\_version, cutoff\_ts, features(JSONB), job\_run\_id |
| 분석 | `prediction`, `report` | model\_id, snapshot\_id, score, shap\_top / dataset\_id, 기간, model\_id, body, validation\_status |
| 모델 (v1.2 신규) | `model_registry` | model\_id, type, params, train\_dataset\_version, feature\_version, job\_run\_id, created\_at |
| 관리 | `dataset`, `job_run`, `process_heartbeat` | seed·파라미터·생성기 버전 / state, heartbeat\_at, run\_id / process, pid, heartbeat\_at |

- 마스터 테이블은 데이터셋끼리 공유하고, `dataset_id`는 사실(fact) 테이블에만 둔다. 각 데이터셋의 재현 정보는 `dataset` 테이블로 관리한다.
- 파티셔닝은 하지 않는다. `(dataset_id, equipment_id, event_ts)` 복합 인덱스만 둔다.
- **제약 조건 (v1.2):**
  - `inspection`: `status <> 'DONE'`이면 `result IS NULL`이어야 한다(CHECK). `is_final`은 부분 unique 인덱스(`UNIQUE(product_id) WHERE is_final`)로 제품당 하나만 허용한다.
  - `inspection_job.event_id`는 UNIQUE, `mqtt_message.msg_id`는 PK다.
  - 계획 경로(`route_step`)와 실제 이력(`product_process`)을 비교할 수 있다. 재작업·재진입은 `visit_seq`로 표현할 수 있지만 파일럿 시나리오에서는 다루지 않는다.
- **이미지 정합성 (v1.2):** 파일명은 `{job_id}.png`로 충돌과 덮어쓰기를 막는다. 임시 파일에 쓴 뒤 rename한다. 점검 Job은 양방향으로 돈다. DB 참조가 없는 파일은 격리 폴더로 옮기고, 파일이 없는 레코드는 오류로 표시한다.

## 6. 기술 스택 및 라이선스

| 역할 | 선택 | 라이선스 |
| --- | --- | --- |
| API | FastAPI | MIT |
| 카메라 | OpenCV | Apache 2.0 |
| 결함 검출 | RT-DETR R18 (공식 구현 또는 HF Transformers 구현) | 코드는 Apache 2.0. 사전학습 가중치는 Phase 0에서 모델 ID를 확정한 뒤 확인 |
| 딥러닝 | PyTorch | BSD |
| 라벨링 | Label Studio Community 또는 CVAT | Apache 2.0 / MIT |
| MQTT | Mosquitto(persistence on), paho-mqtt | EPL-2.0 / EDL-1.0 |
| DB | PostgreSQL | PostgreSQL License |
| ML | CatBoost, scikit-learn, SHAP | Apache 2.0 / BSD / MIT |
| 스케줄러 | APScheduler | MIT |
| LLM | Ollama(CPU 전용) + Qwen3 4B 이하 (4-bit 양자화) | MIT / Apache 2.0. 실제로 쓸 모델 버전의 가중치 라이선스 확인 |
| UI | Streamlit | Apache 2.0 |
| 의존성 점검 | pip-licenses | 하위 의존성까지 라이선스 목록 산출 |

**라이선스 대장 (v1.2):** 실제로 설치하는 패키지, 코드 저장소, 가중치 파일, 데이터셋마다 버전, URL, 라이선스, 확인일을 기록한다. Phase 0에서 작성하고, 버전을 올릴 때 다시 확인한다.

**제외한 것**

아래 판단은 2026-12-09에 확인한 공식 라이선스 페이지를 근거로 하며, 실제 채택하는 버전을 라이선스 대장에서 다시 확인한다.

- **Ultralytics YOLO (v5, v8, 11, 26):** AGPL-3.0이다. 사내 도구에 쓰면서 소스를 공개하지 않으려면 유료 Enterprise License가 필요하고, 우리 데이터로 학습한 가중치에도 AGPL이 적용된다.
- **YOLOv7, YOLOv9:** GPL-3.0이라 제외한다.
- **YOLO-NAS:** 사전학습 가중치에 상업 사용 제한이 있고 유지보수가 중단됐다.
- **YOLOX:** Apache 2.0이다. 검토한 YOLO 계열 후보 가운데 별도 라이선스 없이 상업적으로 쓸 수 있는 것은 YOLOX뿐이다. RT-DETR 학습이 4GB VRAM에서 어려우면 대체 후보로 쓴다.
- **RT-DETR 후속 계열 (대체 후보):** D-FINE과 DEIM은 Apache 2.0이다. RF-DETR은 Nano\~Large만 Apache 2.0이고 Atto/Femto/Pico/XL/2XL은 제외한다.
- **MinIO:** AGPL-3.0이라 이미지 저장소로 쓰지 않고 Local FS를 쓴다.
- **TimescaleDB:** 주요 기능이 Timescale License(TSL)라서 순수 PostgreSQL을 쓴다.
- **Docker Desktop:** 일정 규모 이상 기업은 상업 사용이 유료라서 쓰지 않는다.

## 7. 시연 데이터셋 2종

| 구분 | A. 정상 분포 (Baseline) | B. 인과관계 주입 (Scenario) |
| --- | --- | --- |
| 목적 | 이상 감지·SPC 시연, 평상시 기준선 | 원인 분석(CatBoost + SHAP)과 LLM 리포트 시연 |
| 센서·공정 값 | 정상 범위 안에서 노이즈와 일주기 변동 | 특정 조건을 주입 (예: 습도 상승, 정비 후 경과 시간 증가, 특정 공급업체 Lot) |
| 불량 | 낮은 기저 불량률, 요인과 무관 | 조건이 충족되면 불량률과 특정 결함 class 확률이 상승 |
| 기대 결과 | SHAP에서 뚜렷한 요인 없음 | SHAP Top 요인이 주입한 조건과 일치 |

**실시간 경로와 분석 경로는 분리한다.** 실시간 카메라 판정은 실제 사진을 기반으로 하므로 시뮬레이터 센서값과 인과관계가 없다. 그래서 분석 시연은 센서값과 검사 결과를 함께 만든 **합성 이력 데이터**로 하고, 카메라 시연은 실시간 판정 흐름을 보여주는 데만 쓴다. 둘은 `dataset_id`로 구분한다. 실시간 연동 연출은 하지 않는다.

**시연 B의 의미:** 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾아내는지 확인하는 **기능 검증**이다. 실제 공정의 불량 원인을 분석하는 성능을 뜻하지 않는다. 이 점을 화면과 리포트에 명시한다.

**데이터셋별 역할 (v1.2)**

| 데이터 | 학습 | 검증 | 시연 |
| --- | --- | --- | --- |
| A (평상시) | Isolation Forest, SPC 관리 한계 | 이상 점수 분포 확인 | 평상시 화면, 뚜렷한 원인이 없음을 보여줌 |
| B (원인 주입) | CatBoost (train 구간) | val 구간에서 모델·임계값 선정, test 구간은 최종 확인용 | 원인 후보 순위와 LLM 리포트 |
| B 라벨 셔플 (대조군) | CatBoost | 의미 있는 요인이 나오지 않는지 확인 | 시연하지 않음 (검수용) |
| 실물 더미 샘플 사진 | RT-DETR (train) | val로 모델·임계값 선정, test는 최종 확인용 | 실시간 카메라 시연 |

비전 데이터는 **원본 샘플 단위로 묶어서** train/val/test로 나눈다. 같은 샘플을 여러 각도에서 찍은 사진은 한 세트에만 들어가고, 증강은 분할한 뒤에 한다.

## 8. 구축 단계

0. **Phase 0 PoC (v1.2):** RT-DETR 학습·추론과 CPU LLM을 실측하고, 11장 기준으로 모델과 실행 방식을 확정한다. 라이선스 대장을 작성한다.
1. **데이터 기반:** PostgreSQL과 Mosquitto를 설치하고 스키마를 만든다. 생산·센서 시뮬레이터(A/B)와 Ingestor를 만든다.
2. **비전 데이터:** 실물 더미 결함 샘플을 제작해 촬영하고 라벨링한다. 원본 샘플 단위로 train/val/test를 나눈다.
3. **비전 모델:** RT-DETR-R18을 fine-tuning한다. Vision Worker와 `inspection_job` 상태 관리를 연결한다.
4. **판정·분석:** 룰/SPC, Alert 태깅, Feature Snapshot, CatBoost, Isolation Forest, SHAP, `job_run`, `model_registry`를 만든다.
5. **LLM·UI:** JSON 출력 검증을 갖춘 Ollama 리포트, 템플릿 대체 리포트, Streamlit 4개 화면, A/B 시연 시나리오를 만든다.
6. **검수:** 12장 기준으로 검수표를 작성한다.

## 9. 미결정 사항 및 리스크

### 미결정 사항

1. **실물 더미 샘플:** 대상 물체(재질·형태), 결함 class, 제작 방법, 목표 샘플 수와 촬영 수를 정해야 한다.
2. **카메라 종류:** USB 웹캠으로 할지 산업용 카메라로 할지 정해야 한다.
3. **시나리오 B 주입 조건:** 어떤 요인을 얼마나 강하게 주입할지 정해야 한다.
4. **검수 기준 확정과 승인 주체:** 11·12장의 수치는 초안이다. 확정할 사람이 정해져야 한다.
5. **확장 단계 하드웨어:** 사양이 미정이다.

### 리스크

- **VRAM 4GB (GTX 1650 Ti):** RT-DETR 학습 시 배치 크기와 해상도를 크게 낮춰야 할 수 있다. GTX 16 시리즈는 Tensor Core가 없어서 Mixed Precision으로 얻는 속도 이득이 작을 수 있다. Phase 0 실측 결과로 판단한다.
- **RAM 16GB:** CPU에서 LLM을 돌리면 메모리를 수 GB 더 쓴다. 리포트는 시연 시간이 아닐 때 생성하고, 실패하면 템플릿 리포트로 대체한다.
- **실물 더미 샘플의 한계:** 직접 만든 결함으로 얻은 비전 성능은 실제 제품에서의 성능을 보장하지 않는다.
- **합성 데이터 오해:** 시연 B 결과를 실제 원인 분석 성능으로 오해할 위험이 있다. 화면과 리포트의 표기로 통제한다.
- **실제 라인 확장:** MES/PLC에서 제품 ID와 공정 이력을 받아오는 연동이 먼저 되어야 한다. (13장 게이트)

## 10. 설계 검토 반영 내역 (v1.1)

설계 검토 질문서 2건(G, C)의 지적을 다음과 같이 반영했다.

| 지적 | 반영 |
| --- | --- |
| 제품-설비 매핑 누락 (G-Q1, C-B01·B02·F01) | 5장 `product_process` 추가, 4.3 Feature를 투입\~배출 구간 기준으로 집계 |
| product\_id 발급 주체 (G-Q2, C-A01·A02) | 4.1 생산 시뮬레이터가 발급, 이벤트 트리거 캡처 |
| dataset\_id와 마스터 테이블 (G-Q3, C-F04) | 5장 마스터 공유, `dataset` 테이블 추가 |
| 단일 프로세스 (G-Q4, C-G01) | 3장 프로세스 5개로 분리 |
| 실시간 연동 연출 (G-Q5) | 반영하지 않음 (결정) |
| 자원 경합 (G-Q6, C-G04) | 3장 GPU 사용 원칙, 9장 리스크 |
| 파티셔닝 (G-Q7) | 5장에서 제거 |
| 결함 데이터 0건과 RT-DETR (G-Q8-1, C-C01·C02) | 더미 데이터로 RT-DETR 유지, 대체 후보로 YOLOX와 D-FINE |
| CatBoost 필요성 (G-Q8-2, C-D03) | 유지하되 NG 이진 예측으로 한정 |
| LLM 환각 (G-Q9) | 4.3 템플릿 주입과 출력 제약 |
| SHAP 인과 해석 (C-D01·D02) | 4.3과 7장에서 "원인 후보" 표현 |
| 타임스탬프와 재검사 (C-A03·B03·B04·F01) | 4.1, 4.2, 5장 |
| 임계값과 SPC (C-C04·E-01·E-02) | 4.1, 4.2 |
| 촬영 조건 (C-A04) | 5장 `camera_config` |
| 비전 성능 검증 (C-C03) | 8장 |
| Isolation Forest 기준 (C-D04) | 4.3 |
| 미래 정보 유입 (C-D05) | 4.3 |
| 이미지와 DB 정합성 (C-F03) | 5장 |
| 배치 Job 관리 (C-G02) | 4.3 `job_run` |
| MQTT 신뢰성 (C-G03) | 4.2 QoS 1과 msg\_id |
| 라이선스 범위 (C-H01) | 6장 가중치와 의존성까지 확인 |

**파일럿 범위 밖으로 둔 항목:** 13장 게이트 표로 옮겼다. 브로커 영속화(persistence)는 비용이 낮아서 v1.2부터 적용한다.

## 11. Phase 0 PoC 기준 (초안, v1.2)

구현에 들어가기 전에 사내 PC(GTX 1650 Ti 4GB, RAM 16GB)에서 측정한다. 아래 수치는 **초안**이며 승인 주체가 확정한다.

### 11.1 RT-DETR-R18 학습

| 항목 | 기준 설정 | 통과 기준 |
| --- | --- | --- |
| 입력 해상도 / 배치 | 640×640, 배치 4. 안 되면 배치 2 + Gradient Accumulation(유효 배치 8) | 최대 VRAM 3.5GB 이하 |
| 메모리 절감 | Mixed Precision(AMP) 적용. 그래도 넘치면 512×512로 낮춤 | OOM 없이 1 epoch 완료 |
| 학습 시간 | 샘플 사진 약 1,000장 기준 | 전체 학습이 12시간 안에 끝남 |

### 11.2 RT-DETR-R18 추론 (P2 상주)

| 항목 | 통과 기준 |
| --- | --- |
| 상주 VRAM | 1.5GB 이하 |
| 지연 시간 | 장당 p95 300ms 이하 (전처리 포함) |
| 이벤트 수신부터 DB 반영까지 | p95 1초 이하 |
| 처리량 | 초당 2장 이상 |

### 11.3 CPU LLM (Ollama + Qwen3 4B 4-bit)

| 항목 | 통과 기준 |
| --- | --- |
| GPU 미사용 확인 | LLM 실행 중 nvidia-smi에 Ollama 프로세스가 없음 |
| 모델 로딩 | 60초 이하 |
| 리포트 1건 생성 | 3분 이하 |
| 메모리 | 전체 시스템 RAM 최대 14GB 이하 (2GB 이상 여유) |
| 다른 프로세스 영향 | LLM 실행 중 P2 추론 p95 증가 20% 이하 |
| 언로드 후 | 메모리가 실행 전 수준 ±10%로 돌아옴 |

### 11.4 장시간 운영

- 모든 프로세스와 시뮬레이터를 2시간 연속 실행해 프로세스 비정상 종료 0건, 메모리 증가 10% 이하를 확인한다.

### 11.5 모델 전환 규칙

- 11.1이나 11.2를 통과하지 못하면 D-FINE-S, 그다음 YOLOX-S 순서로 같은 test 세트에서 비교한다.
- 비교 순서는 ① 라이선스(Apache 2.0 등 허용 라이선스만), ② NG Recall, ③ 추론 지연, ④ 유지보수 상태(최근 12개월 안에 릴리스가 있는지)다.
- 11.3을 통과하지 못하면 Qwen3 1.7B로 낮추고, 그래도 안 되면 템플릿 리포트만 쓴다.

## 12. 파일럿 검수 기준 (초안, v1.2)

| 영역 | 항목 | 합격 기준 |
| --- | --- | --- |
| 기능 | A/B 시연 시나리오 | 각각 3회 연속 처음부터 끝까지 재현 성공 |
| 정합성 | 검사 이벤트 처리 | 2시간 운영(제품 약 5초 간격) 중 `inspection_job` DONE 비율 99% 이상. MISSED와 FAILED는 100% 기록 |
| 정합성 | 센서 메시지 적재 | 정상 운영 중 발행 건수와 `mqtt_message` 건수 일치(누락 0), 중복 적재 0 |
| 정합성 | 최종 판정 | 제품당 `is_final`이 2건 이상인 경우 0 |
| 정합성 | 이미지-DB | 점검 Job 결과 고아 파일 0, 고아 레코드 0 |
| 정합성 | Alert 태깅 | `product_alert`가 SQL로 다시 계산한 결과와 100% 일치 |
| 성능 | 비전 (더미 샘플 test 세트) | NG Recall 0.90 이상, Precision 0.80 이상, class별 AP50 0.60 이상 (class 확정 후 재조정) |
| 성능 | 실시간 검사 | 11.2 기준 충족 |
| 성능 | 배치 분석 | 데이터셋 B 전체 기준 Feature → CatBoost → SHAP이 30분 안에 끝남. 5회 실행 중 실패 0 |
| 분석 | 패턴 검출 (기능 검증) | B에서 seed 5개 모두 주입 조건이 SHAP Top 3 안에 포함 |
| 분석 | 대조군 | 라벨 셔플 B의 PR-AUC가 기저 불량률 ±0.05 이내 |
| 재현성 | 데이터 재생성 | 같은 seed로 다시 만든 데이터셋의 hash가 일치 |
| LLM | 출력 검증 | 리포트 20건 중 숫자·Feature 검증 위반이 그대로 노출된 경우 0. 위반 시 템플릿 대체 100% |
| 안정성 | 연속 운영 | 2시간 동안 프로세스 비정상 종료 0. 자동 재시작이 일어나면 데이터 유실 0 |

**제출물:** 설계서, 코드 저장소, 라이선스 대장, Phase 0 PoC 결과서, 시연 시나리오, 검수 결과표

**승인 주체:** 미정 (9장 미결정 사항)

## 13. 범위 외 항목과 실제 라인 적용 게이트 (v1.2)

| 항목 | 제외 사유 | 파일럿에서 허용하는 영향 | 실제 라인 적용 전 필수 조건 |
| --- | --- | --- | --- |
| 백업·복구 | 시연 데이터는 seed로 다시 만들 수 있음 | PC 장애 시 데이터를 다시 생성 | 백업 정책과 RPO/RTO 정의 |
| MQTT 브로커 고가용성 | PC 1대 구성 (persistence는 적용) | 브로커 장애 동안의 메시지는 유실되고 누락 탐지로 기록 | 브로커 이중화 또는 클러스터 |
| 센서 교정 이력 | 센서가 시뮬레이터임 | 없음 | 교정 이력 관리와 연동 |
| 외부 배포 라이선스 | 사내 시연 전용 | 없음 | 배포 형태별 법무 검토 |
| MES/PLC 연동 | 시뮬레이터로 대체 | 제품 ID가 실제 제품과 무관 | MES에서 제품 ID와 공정 이력 수신 |
| 재작업·재진입 시나리오 | 스키마만 지원 | 해당 시나리오는 시연하지 않음 | 재작업 흐름 테스트 |
| 실시간 Feature·예측 | 배치만 구현 | 실시간 불량 예측 경고 없음 | 실시간 경로 구현 |
| 물리적 재촬영 | 재판정만 허용 | 재촬영 이력 없음 | 재투입 공정 이력 설계 |

## 14. 2차 설계 검토 반영 내역 (v1.2)

| 지적 | 반영 |
| --- | --- |
| 이벤트와 DB 경합 (G-Q1) | 4.1-1 시뮬레이터가 직접 커밋한 뒤 이벤트 발행, P2 방어 재시도 |
| 재검사 시 Feature 구간 (G-Q2) | 4.1-6 같은 이미지 재판정만, 구간은 최초 투입\~배출로 고정 |
| Ollama VRAM 충돌 (G-Q3) | 3장 CPU 전용, 11.3 검증 |
| 더미 데이터와 카메라 시연의 괴리 (G-Q4, C-Q11) | 1장 실물 더미 샘플 제작·촬영·학습 |
| Alert-제품 매핑 (G-Q5, C-Q5) | 4.2, 5장 `product_alert` |
| inspection의 dataset\_id (G-Q6) | 5장 |
| 임계값 캐시 (G-Q7) | 4.1-4 10초 갱신과 threshold\_version 기록 |
| 가중치 라이선스 (G-Q8, C-Q23) | 6장 라이선스 대장, Phase 0에서 확정 |
| QoS 1 중복과 유실 (C-Q1·Q2) | 4.1 inspection\_job 상태 관리, 영속 세션, MISSED, 누락 탐지 |
| 공정 이력 구조 (C-Q3·Q8) | 5장 process\_instance\_id, visit\_seq, status, route |
| msg\_id와 Long Format (C-Q4) | 4.2, 5장 mqtt\_message 분리, UNIQUE(msg\_id, metric) |
| 실행 상태와 판정 결과 (C-Q6·Q7) | 4.1 상태 전이도, 5장 CHECK와 부분 unique |
| maintenance\_log 귀속 (C-Q9) | 5장 데이터셋별 |
| 이미지-DB 정합성 (C-Q10) | 5장 양방향 점검 |
| 데이터 누수와 분할 (C-Q12·Q13·Q14) | 7장 역할표, 4.3 Lot 기준 분할 |
| Feature 함수 범위 (C-Q15) | 4.3-1·8 |
| 재현성 (C-Q16) | 4.3-7 model\_registry |
| 자원 경합 (C-Q17·Q19) | 3장 자원 원칙, 11장 |
| 4GB 학습 가능 여부 (C-Q18) | 11장 Phase 0 |
| job\_run 복구 (C-Q20) | 4.3-6 |
| LLM 숫자 검증 (C-Q21·Q22) | 4.3-5 JSON 출력, 필드 참조, 자동 검증, 대체 리포트 |
| 라이선스 표현 (C-Q24) | 6장 근거 날짜, 표현 한정 |
| 범위 외 경계 (C-Q25) | 13장 게이트 표 |
| 검수 기준 (C-Q26) | 12장 초안 |
