# 비전 AI + 환경 판정 파일럿 시스템 설계서

Dec 11, 2026 · @yunnhho · v1.6 (DDL: `pilot_schema_v1_5.sql` 변경 없음, 검증: `pilot_schema_v1_5_test.sql`). v1.6은 파일럿 검수 결과(`docs/검수_결과표.md`) 반영본이다 (18장)

## 1. 개요 및 결정 사항

카메라로 촬영한 제품의 **결함 종류·위치를 판정하는 비전 AI**와, **환경·공정·설비·자재 데이터를 판정·분석하는 AI**를 결합한 사내 파일럿이다. 샘플 데이터로 시연하며, 상업 사용이 가능한 라이선스의 오픈소스만 사용한다.

| 항목 | 결정 |
| --- | --- |
| 목표 수준 | 샘플(더미) 데이터 기반 사내 파일럿 (시연용) |
| 비전 출력 | 결함 종류 + 위치 (Object Detection, RT-DETR 유지) |
| 비전 시연 방식 | 실물 더미 결함 샘플을 직접 제작하고, 촬영한 사진으로 학습·시연. **(v1.6)** 실물 샘플이 준비되기 전에는 공개 데이터 NEU-DET(Roboflow `pavithraa-sekar/neu-surface-defect-dataset` v1, CC BY 4.0)로 대체하며, 이때 비전 지표는 "NEU-DET 대체 데이터 기능 검증"으로 표기한다 |
| 이미지 입력 | 실시간 카메라. 생산 시뮬레이터의 "검사 위치 도착" 이벤트로 자동 캡처 |
| 제품 식별 | 생산 시뮬레이터가 product\_id, Lot, 교대조, 경로 버전을 발급하고 제품 데이터와 Outbox 이벤트를 한 트랜잭션으로 커밋 |
| 재검사 | REVIEW 판정만 수동 재판정 대상. 같은 이미지로 재판정하고 물리적 재촬영은 없음 |
| 환경 데이터 수집 | IoT 센서 (MQTT). 파일럿은 센서 시뮬레이터로 대체 |
| 시연 데이터 적재 (v1.4) | 합성 이력 데이터셋 A/B는 **DB에 직접 일괄 적재**한다. `received_ts`는 `event_ts`에 모의 지연 분포를 더해 만든다. MQTT는 실시간 스트림에만 쓴다 |
| 데이터 범위 | 환경(온도·습도 등), 공정 파라미터, 자재·Lot·공급업체, 설비 상태, 생산 컨텍스트 |
| 백엔드 | Python (FastAPI). 언어는 하나로 통일하고 프로세스는 역할별로 분리 |
| 분석 | 룰/SPC + CatBoost + Isolation Forest + SHAP. SHAP 결과는 "예측 기여 요인 / 원인 후보"로 표현. 파일럿은 배치 분석만 구현 |
| Feature 시간 기준 | 발생 시각과 수신(인지) 시각이 **모두** cutoff 이전인 데이터만 사용. 센서, 공정 파라미터, 설비 상태, 정비 이력, Alert 모두 같은 기준 (v1.4) |
| LLM | Ollama 로컬. 서버 프로세스 단위로 GPU를 숨겨 CPU 전용으로 실행 |
| UI | Streamlit |
| 접근 통제 | API·UI는 localhost 또는 사내망에만 바인딩하고 Windows 방화벽으로 접근 IP를 제한. 수동 재판정과 설정 변경 시 작업자명·사유 입력 필수 |
| 백업 (v1.4) | 다시 만들 수 없는 자산(실물 이미지, 라벨 export, 모델 가중치, DB 덤프)을 **매일** 외장 디스크 또는 NAS에 복사 |
| 실행 환경 | 사내 Windows PC: GeForce GTX 1650 Ti (VRAM 4GB), RAM 16GB. 확장 단계 사양은 미정이므로 장비에 따라 달라지는 값은 설정 파일로 분리 |
| 시연 데이터셋 | 2종(정상 분포 / 인과관계 주입) 모두 생성·시연 |
| 실시간 연동 연출 | 넣지 않음. 실시간 경로와 분석 경로는 분리 유지 |
| 장시간 안정성 검수 (v1.4) | 2시간 연속 운영 필수, 8시간(업무 하루) 연속 운영 권장 |

## 2. 유사 시스템 조사 요약

- **환경 센서:** 온도·습도 외에 소음·진동·분진까지 수집해 검사 수준을 조절하는 사례가 있다. ([USPTO 11216935](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11216935))
- **불량 원인:** 최종 검사에서 걸린 불량은 앞 공정의 온도 변동, 설비 설정 오류, 원자재 편차에서 비롯되는 경우가 많다. ([Manufacturing Today](https://manufacturing-today.com/tech-brief/predictive-quality-early-defect-detection/))
- **공정 파라미터:** 실측값뿐 아니라 목표값 대비 편차와 범위 이탈 여부를 별도 feature로 쓴다. ([Oracle Adaptive Intelligent Apps](https://docs.oracle.com/cloud/latest/adaptive-intelligent-apps-mfg/AIMUG/T667475T667485.htm))
- **비전 데이터 관리:** 이미지와 함께 제품 식별정보, 생산 시점, 공정 단계, 검사 결과를 묶어 관리해야 한다. ([Alchera](https://www.alchera.ai/resource/blog/data-smart-factory-quality-inspection-vision-ai-data-pipeline-implementation))

**설계 원칙:** 모든 데이터는 `product_id`와 **공정 이력(설비별 투입·배출 시각)**으로 연결한다. 센서 데이터는 설비와 시간 기준으로 저장하고, 제품과는 `product_process`를 거쳐 연결한다. (v1.1)

## 3. 전체 아키텍처

```
[생산 시뮬레이터] --(1) product / product_process / outbox_event 한 트랜잭션 커밋--> PostgreSQL
  └ Outbox 발행 루프 --(2) 미발행 이벤트 발행(QoS 1) → published_at 기록--> Mosquitto (persistence on)
[센서 시뮬레이터 A/B] --QoS 1: factory/{dataset}/{line}/{equipment}/{category}--> Mosquitto
                                    |
      +-----------------------------+------------------------------+
      v                             v                              v
 P1 Ingestor                 P2 Vision Worker                P3 Batch Worker
 수신 → 원본+측정값 커밋         수신 → inspection_job 커밋       APScheduler + job_run lease
 → 수동 ACK                    → 수동 ACK                     → Feature Snapshot
 룰/SPC 판정, Alert            → Claim(SKIP LOCKED, lease)     → CatBoost / IF / SHAP
                             → 캡처 → 품질 검사 → 저장          → Alert 태깅
                             → RT-DETR(GPU) → 판정             → Ollama(CPU) 리포트 + 검증
      |                             |                              |
      +--------------> PostgreSQL <-+---------> Local FS (이미지)
                           ^
        P4 FastAPI (조회·설정·REVIEW 재판정, 사내망 전용)   P5 Streamlit (화면, 사내망 전용)
```

**Windows PC 배포**

- **프로세스 분리와 감독 (v1.3):** P1\~P5를 각각 별도 프로세스로 실행한다. 실행 스크립트는 PID와 `process_heartbeat`를 함께 확인해 꺼진 프로세스를 다시 띄운다. 재시작 간격은 5초에서 시작해 최대 5분까지 늘리고(backoff), 10분 안에 5회를 넘으면 재시작을 멈추고 Alert를 남긴다. 종료 신호를 받으면 진행 중 트랜잭션 롤백, MQTT 연결 해제, 임시 파일 정리를 한다. 프로세스마다 lock 파일을 두어 같은 Client ID로 두 개가 동시에 뜨지 않게 한다. 확장 시에는 Windows 서비스(NSSM 등)로 등록한다.
- **자원 원칙:** 프로세스를 분리해도 CPU·RAM·GPU는 자동으로 나뉘지 않으므로 다음 규칙을 둔다.
  - **GPU 단일 점유:** GPU는 P2의 RT-DETR 추론만 쓴다. 학습은 P2를 멈춘 상태(학습 모드)에서만 실행한다.
  - **LLM은 CPU 전용 (v1.3):** Ollama 서버 프로세스를 `CUDA_VISIBLE_DEVICES`를 비운 상태로 띄워 서버 단위로 GPU를 숨긴다. 요청별 옵션 방식은 쓰지 않는다. 스레드 수를 제한(`num_thread`)해 다른 프로세스의 CPU를 남긴다. 검증 방법은 11.3에 정의한다. **(v1.6)** Windows에서는 서버 환경 변수 `CUDA_VISIBLE_DEVICES=-1`, `OLLAMA_VULKAN=0`을 함께 주고, 요청마다 `num_thread=1`을 명시한다(2 이상이면 P2 p95가 33% 넘게 늘어남, Phase 0 결과서).
  - **DB 연결:** 프로세스마다 커넥션 풀 상한을 두고, Streamlit은 연결을 캐시해 재사용한다.
  - 수치 목표는 Phase 0 실측으로 확정한다. (11장)
- **운영 설정 (v1.3):** 시연 PC는 절전, 자동 업데이트, 화면 잠금을 끈 상태로 운영한다.
- **접근 통제 (v1.3):** P4·P5는 localhost 또는 사내망에만 바인딩한다. 수동 재판정과 설정 변경은 작업자명과 사유를 반드시 입력받아 감사 기록으로 남긴다. DB와 MQTT 접속 정보는 환경 변수로만 주입한다.
- **설치:** PostgreSQL, Mosquitto, Ollama, Python을 네이티브로 설치하고 Docker는 쓰지 않는다.
- **장비 독립성:** device(cuda/cpu), 모델 크기, 배치 크기, 입력 해상도를 설정 파일로 분리한다.

**v1.4 추가 운영 규칙**

- **P2 동시 처리 수준 1:** P2는 Worker 1개, 추론 동시 처리 1로 고정한다. `SKIP LOCKED`와 lease는 병렬 처리용이 아니라 재시작 후 미완료 Job 회수와 이전 Worker 차단용이다.
- **프로세스 우선순위:** P1·P2는 Windows 우선순위 NORMAL, P3와 Ollama는 BELOW\_NORMAL로 실행해 실시간 경로가 먼저 CPU를 얻게 한다.
- **PC 재기동 시 복구 순서:** PostgreSQL → Mosquitto → P1 → P2(만료된 lease 회수) → 생산 시뮬레이터(Outbox 재발행) → P3 → P4·P5 순서로 띄운다. 모두 뜬 뒤 정합성 점검 Job(이미지-DB, 미종료 Job, 미발행 Outbox)을 한 번 실행한다.
- **백업:** 매일 실물 이미지, 라벨 export, 모델 가중치와 `model_registry` artifact, `pg_dump` 결과(설정·감사·검사·분석 이력)를 외장 디스크 또는 NAS에 복사한다. 합성 데이터는 seed로 다시 만들 수 있으므로 생성 파라미터만 백업한다. 복구 절차는 검수 때 한 번 시험한다.

**v1.5 추가 운영 규칙**

- **기동 완료(READY) 판정:** 각 프로세스는 초기화(DB 연결, MQTT 구독, P2는 카메라 열기와 모델 로드)를 마치면 `process_heartbeat.status`를 READY로 기록한다. 실행 스크립트는 READY를 확인한 뒤 다음 프로세스를 띄우고, 제한 시간 안에 READY가 없으면 기동을 멈추고 Alert를 남긴다. P2는 READY 이후에만 Job을 회수하고, dwell이 이미 지난 Job은 바로 MISSED로 처리한다.
- **중복 실행 방지:** lock 파일은 OS 수준 파일 잠금(Windows `msvcrt.locking`)으로 건다. 프로세스가 죽으면 잠금이 자동으로 풀리므로 남은 파일과 살아 있는 프로세스를 구분할 수 있다. heartbeat가 60초 넘게 끊기면 강제 종료한 뒤 재시작한다. **(v1.6)** HTTP health 검사(P4·P5)도 같은 유예를 둔다. 60초 동안 연속으로 실패할 때만 재시작하고, 한 번 실패로는 재시작하지 않는다.
- **생산 시뮬레이터 재기동:** DB에서 `IN_PROGRESS`인 공정을 조회해 **이어서 진행**한다. 멈췄던 시간을 반영해 `out_ts`를 기록하고 다음 공정에 투입하며, `resume_count`를 올린다. 이미 만든 Outbox 이벤트는 새로 만들지 않고 미발행분만 재발행한다. dwell이 이미 지난 검사는 P2가 MISSED로 처리한다.
- **백업 완결성:** 임시 폴더에 복사한 뒤 hash manifest를 만들고 완료 표시까지 끝난 것만 유효한 백업으로 본다. DB는 `pg_dump`의 일관된 스냅샷을 쓴다. 실패하면 3회 재시도하고 UI에 Alert를 띄운다. 복구 시험에는 DB, 이미지, 모델 레지스트리, 설정, 라벨 버전, DB-이미지 참조 정합성을 모두 포함한다.
- **백업 순서 (v1.6):** 운영 중 백업은 DB 덤프를 먼저 하고 이미지 파일을 나중에 복사한다. 반대 순서면 그 사이 커밋된 검사의 이미지가 백업에서 빠진다(검수 1차 복구 시험 실패). 복구 시험의 이미지 비교에서는 합성 이력(`synthetic://` 가상 경로)과 백업 전에 이미 MISSING/CORRUPT로 판정된 이미지를 뺀다.
- **백업 위치 (v1.6):** 원본과 다른 물리 디스크여야 한다. 파일럿 PC에는 C: 하나뿐이라 검수 때 같은 디스크(`C:/pilot_backup`)에 두었고, 이를 제한 사항으로 남긴다. 위치는 `PILOT_BACKUP_TARGET`으로 바꾼다.

## 4. 데이터 플로우

### 4.1 실시간 경로 (제품 1개 기준)

1. **제품 생성:** 생산 시뮬레이터가 `product`, `product_process`, `outbox_event`를 한 트랜잭션으로 커밋한다. `product_process`는 시뮬레이터만 기록·갱신하고 P1은 손대지 않는다.
2. **이벤트 발행:** 시뮬레이터 안의 발행 루프가 미발행 `outbox_event`를 QoS 1로 발행하고 `published_at`을 기록한다. 발행한 뒤 기록하기 전에 종료되면 같은 이벤트가 다시 발행되며, 소비자가 event\_id로 중복을 걸러낸다.
3. **이벤트 수신:** P2는 이벤트를 받으면 `inspection_job`을 event\_id 기준으로 만들고(`ON CONFLICT DO NOTHING`) 커밋한 뒤에 수동 ACK한다.
4. **Claim (v1.4):** P2는 `SELECT … FOR UPDATE SKIP LOCKED`로 Job을 가져오면서 `attempt_no`를 올리고 `locked_by`와 `lease_until`을 정한다. 이후 모든 상태 갱신은 `WHERE job_id = ? AND attempt_no = ? AND locked_by = ? AND lease_until > now()` 조건으로 한다. lease가 만료되면 아직 아무도 다시 가져가지 않았더라도 이전 Worker의 쓰기는 거부된다. 처리 중에는 lease를 주기적으로 연장한다.
5. **캡처 (v1.4):** `CAPTURING`에 들어가며 `capture_started_at`을, 프레임을 받으면 `frame_acquired_at`을 기록한다. **`frame_acquired_at ≤ dwell_end_ts`**일 때만 유효한 사진이고, dwell이 끝난 뒤 받은 프레임은 버리고 `MISSED`로 기록한다. 캡처 재시도도 dwell 안에서만 한다. 캡처 오류는 `error_code`(CAM\_TIMEOUT, CAM\_DISCONNECTED, EMPTY\_FRAME, CORRUPT\_IMAGE)로 남긴다.
6. **품질 검사:** 추론 전에 밝기와 흐림(Laplacian 분산)을 검사한다. 실패하면 `FAILED_FINAL` + `IMAGE_INVALID`로 기록하며 NG로 판정하지 않는다. **(v1.6)** 흐림 기준은 단일 고정값이 아니라 camera\_config별 보정값이다. 카메라나 데이터를 도입할 때 정상 이미지의 Laplacian 분산 분포를 측정해 정한다. NEU-DET에서는 15로 두면 정상 이미지의 30%가 거부되어 train 최솟값(2.06)에 맞춰 2.0으로 낮췄다.
7. **저장 (v1.4):** 임시 파일 `{job_id}_{attempt_no}.{token}.tmp`에 쓴 뒤 `{job_id}_{attempt_no}.png`로 rename한다. 시도마다 파일이 다르므로 이전 Worker가 늦게 rename해도 새 시도의 파일과 섞이지 않는다. DB에는 소유권 조건부 UPDATE가 성공한 시도의 경로만 기록한다. 재시작 후에는 자기 시도의 확정 파일만 sha256과 크기를 검증한 뒤 재사용한다. 소유권이 없는 시도의 파일은 점검 Job이 격리한다.
8. **추론·판정 (v1.4):** class마다 `ng_th`, `review_th`, `severity`를 둔다. 검출 score가 `ng_th` 이상이면 NG, `review_th` 이상 `ng_th` 미만이면 REVIEW, `review_th` 미만은 무시한다. 결함이 여러 개면 가장 나쁜 결과를 이미지 판정으로 쓴다(NG > REVIEW > OK). `severity`가 치명(critical)인 class는 REVIEW 구간 없이 `review_th` 이상이면 바로 NG로 판정할 수 있다. 임계값은 10초마다 캐시를 갱신하고 `threshold_version`을 기록한다. `inspection` 행 생성과 Job의 DONE 전환은 한 트랜잭션이다.
9. **수동 재판정:** `result = REVIEW`인 제품만 대상이다. product 행을 잠근 상태에서 MANUAL 판정 행을 만들고, `is_final`을 정하고, 작업자·사유·시각·이전 판정 ID를 남기는 것까지 한 트랜잭션으로 처리한다. 같은 제품의 재판정 요청이 동시에 오면 잠금으로 순서가 정해지고, 나중 요청은 이미 최종 판정이 있으면 거부된다.
10. **재시도 (v1.4):** 횟수는 **최초 1회 + 재시도 최대 3회(총 4회)**다. `FAILED_RETRYABLE`은 산출물이 있는지 확인한 뒤 실패한 단계부터 다시 시도한다. 한도를 넘으면 `FAILED_FINAL`이다. 운영자 재처리는 기존 Job을 재개하며 attempt\_no가 올라간다. `MISSED`는 재처리하지 않는다.
11. **이미지 손상·삭제 (v1.4):** 점검 Job이 파일 누락이나 hash 불일치를 찾으면 해당 검사를 `image_status = MISSING / CORRUPT`로 표시한다. 판정 기록은 남기되 학습 데이터와 검수 지표에서는 제외한다.

**v1.5 추가 규칙**

- **제품 이벤트 규격:** Topic은 `factory/{dataset}/{line}/product/{event_type}`이고 event\_type은 created, step\_in, step\_out, inspect\_arrived 중 하나다. 필수 필드는 event\_id(`outbox_event.event_id`와 같은 값), product\_id, dataset\_id, event\_type, ts(UTC)이고, inspect\_arrived는 equipment\_id와 dwell\_end\_ts가 더 필요하다. topic의 dataset과 payload의 dataset\_id가 다르거나 필수 필드가 빠지면 P2는 Job을 만들지 않고 `message_quarantine`에 격리한다.
- **시각 기준:** `frame_acquired_at`은 카메라 센서의 촬영 시각이 아니라 **PC가 프레임을 받은 시각**이다. `dwell_end_ts`와 같은 PC 시계(UTC)를 쓴다. Phase 0에서 측정한 카메라 지연을 `camera_config.latency_ms`에 두고, 유효 조건은 `frame_acquired_at − latency_ms ≤ dwell_end_ts`다.
- **최종 판정 관계:** AI의 OK/NG는 즉시 최종 판정이다. AI의 REVIEW는 최종이 아니며 MANUAL 판정이 최종이 된다. MANUAL 행의 `prev_inspection_id`는 같은 제품의 AI REVIEW 행만 가리킬 수 있고 trigger로 검증한다. 중복 요청은 최종 판정 부분 unique와 product 행 잠금으로 막는다.
- **attempt\_no와 retry\_count:** `attempt_no`는 Claim할 때마다 1씩 오르는 소유권 토큰이고, `retry_count`는 FAILED\_RETRYABLE이 될 때마다 1씩 오른다. 재시작 후 이어서 할 수 있는 지점은 STORED 이후뿐이다(파일과 hash로 확인). CAPTURED는 프레임이 메모리에만 있으므로 dwell 안이면 다시 촬영하고 아니면 MISSED다.
- **상태 전이 이력:** 모든 상태 변화는 `inspection_job_event`(추가만 가능)에 이전 상태, 다음 상태, attempt\_no, error\_code, 시각, 주체(SYSTEM 또는 운영자)를 남긴다. 최초 실패와 운영자 재처리를 모두 추적할 수 있다.
- **임계값 검증:** CHECK `review_th ≤ ng_th`를 둔다. P2는 기동할 때 모델 class map의 모든 class에 임계값이 있는지 확인하고, 빠진 class가 있으면 READY가 되지 않는다. 최악값 판정 로직은 단위 테스트로 확인한다.
- **이미지 무결성 상태:** `inspection.image_status`를 없애고, 점검 Job의 결과는 `image_check`(추가만 가능)에 이력으로 남긴다. 최신 상태는 뷰로 조회한다. **(v1.6)** 합성 이력 데이터(`image_path`가 `synthetic://`)는 실제 파일이 없으므로 파일 점검 대상에서 뺀다. 이를 빼지 않아 합성 이력 49,579건이 MISSING으로 표시된 적이 있고, append-only 정정 행(job\_run `integrity-correction:synthetic`)으로 바로잡았다.

"이벤트 하나에 한 번만 캡처한다"는 **설계 목표**이며 보장은 아니다. 발행 누락은 Outbox로, 중복은 event\_id로 막고, 놓친 제품은 `MISSED`와 누락 탐지 Job으로 기록한다.

```
inspection_job (실행 상태는 여기서만 관리, P2 동시 처리 1)
RECEIVED → CAPTURING → CAPTURED → STORED → INFERRED → DONE
   │           │            │          │         │
   └───────────┴────────────┴──────────┴─────────┴──→ FAILED_RETRYABLE → 산출물 확인 후 재시도 (최초 1회 + 재시도 3회)
                                                                       └→ FAILED_FINAL (재시도 초과, IMAGE_INVALID 등)
캡처 시작 전 dwell 종료, 또는 frame_acquired_at > dwell_end_ts → MISSED (종료 상태, 재처리 없음)
모든 갱신 조건: attempt_no, locked_by 일치 + lease_until > now()

inspection (판정 결과만 저장, status 컬럼 없음)
AI 판정 (Job DONE과 같은 트랜잭션) → OK | NG | REVIEW   (class별 ng_th / review_th / severity, 이미지 판정은 최악값)
REVIEW → 수동 재판정 (method = MANUAL, 같은 이미지, 작업자·사유 필수) → OK | NG
is_final: OK / NG 판정만 가능, 제품당 1건
최종 판정이 없는 제품 (REVIEW 대기, MISSED, FAILED_FINAL) → UI에 "미판정"
image_status = MISSING / CORRUPT → 학습·검수 지표에서 제외
```

### 4.2 센서 경로 (상시)

- **수신 순서 (v1.3):** P1은 메시지를 받으면 `mqtt_message` 저장과 측정값 펼치기를 한 트랜잭션으로 커밋한 뒤에 수동 ACK한다(paho-mqtt 2.x `manual_ack`, Phase 0에서 동작 확인). msg\_id가 이미 있으면 ACK만 한다.
- **세션 (v1.3):** MQTT 5를 쓰고, 프로세스별로 Client ID를 고정하며 Session Expiry를 설정한다. Mosquitto는 `persistence true`로 운영한다. 발행 측도 QoS 1이다.
- **전달 보장 계층 (v1.3):** 발행 측은 Outbox와 QoS 1 재전송, 브로커는 persistence와 영속 세션, 소비 측은 커밋 후 ACK와 msg\_id·event\_id 기반 중복 제거가 각각 맡는다.
- **Topic (v1.3):** `factory/{dataset}/{line}/{equipment}/{category}`. dataset\_id는 topic으로 정한다. category는 `env`, `process`, `equipment`, `product` 중 하나다. 제품 이벤트도 `mqtt_message`에 원본으로 남기지만 `product_process`는 갱신하지 않는다.
- **Payload:** `{"msg_id": "UUID", "ts": "...(UTC)", "metrics": {...}}`. 발생 시각 `event_ts`와 수신 시각 `received_ts`를 구분해 저장한다.
- **데이터 품질 (v1.3):** `metric_catalog`(단위, 자료형, 허용 범위)를 기준으로 범위를 벗어난 값은 `quality_flag = OUT_OF_RANGE`로 표시해 저장한다. `event_ts`가 수신 시각과 10분 이상 어긋나면 `message_quarantine`으로 격리한다. msg\_id가 같은데 hash가 다르면 `mqtt_message_conflict`에 payload까지 보존한다.
- **룰/SPC:** 규격 한계(Spec)와 관리 한계(Control)를 분리한다. 관리 한계는 데이터셋 A로 산출한다. 환경 이상은 제품 NG로 판정하지 않고 `alert`로만 기록한다.
- **Alert 태깅 (v1.3):** P3가 `product_alert`(PK: product\_id, alert\_id)에 매핑을 저장한다. 조건은 같은 설비에서 `in_ts < alert.end_ts AND out_ts > alert.start_ts`다. 진행 중인 공정(`out_ts` NULL)과 진행 중인 Alert(`end_ts` NULL)는 계산 시각을 끝으로 본다. Alert 구간이 바뀌면 해당 Alert의 매핑을 한 트랜잭션 안에서 지우고 다시 계산하므로, 조회하는 쪽에는 이전 결과나 새 결과만 보인다. 과거 매핑 이력은 보관하지 않는다.

**v1.4 추가 규칙**

- **이력 데이터 적재 경로:** 합성 이력 데이터셋 A/B는 생성기가 DB에 직접 일괄 적재한다. MQTT를 거치지 않으므로 수신 순서, ACK, 격리 규칙은 적용되지 않는다. `received_ts`는 `event_ts`에 모의 지연 분포를 더해 만들고, 일부는 일부러 cutoff 이후로 지연시켜 수신 시각 조건을 시험한다. 지연 분포는 `dataset`에 기록한다.
- **격리 규칙의 적용 범위:** `event_ts`와 `received_ts`가 10분 넘게 어긋나면 격리하는 규칙은 MQTT로 들어오는 실시간 스트림에만 적용한다. 실시간 시뮬레이터는 현재 PC 시각으로 `event_ts`를 찍는다.
- **순서가 바뀐 메시지:** 적재는 도착한 순서대로 하고, 집계와 Feature는 `event_ts` 기준으로 정렬해서 계산하므로 도착 순서가 결과에 영향을 주지 않는다.
- **충돌·격리 처리 절차:** Streamlit에 충돌·격리 목록 화면을 둔다. 운영자가 확인 처리하면 처리자, 시각, 조치를 기록한다. 검수 때는 미처리 건수를 보고한다.
- **Alert 인지 시각:** `alert`에 `detected_at`(룰이 Alert를 만든 시각)을 기록한다.

**v1.5 추가 규칙**

- **일괄 적재의 원본 메시지:** 생성기는 측정값과 함께 `mqtt_message`도 만든다. payload는 실제 JSON으로 만들고 hash를 계산하며, `COPY`로 적재한다. `source` 컬럼으로 실시간 수신(MQTT)과 일괄 적재(BULK)를 구분한다.
- **복합 FK:** `mqtt_message`에 `UNIQUE(msg_id, dataset_id)`를 두어 측정값 테이블의 복합 FK가 성립하게 한다.

### 4.3 분석 경로 (배치)

1. **Feature Snapshot (v1.3):**
   - cutoff는 최초 검사의 `captured_at`이다.
   - 공정 구간은 `[in_ts, min(out_ts, cutoff)]`로 자른다. 진행 중인 공정(`out_ts` NULL)은 cutoff까지만 쓴다.
   - 센서값은 `event_ts ≤ cutoff` **그리고** `received_ts ≤ cutoff`인 것만 쓴다. 검사 시점에 실제로 알 수 있었던 정보만 남기므로, 늦게 도착한 데이터는 들어가지 않고 Snapshot을 다시 만들어도 결과가 같다.
   - 방문 선택은 `in_ts < cutoff`인 모든 방문이다. 파일럿은 재작업이 없어 단계마다 방문이 한 번뿐이다.
   - Feature는 설비별 Feature와 제품 단위 Feature로 나눈다. 각 Feature의 원천 테이블, 조인 키, 시간 구간, 집계 함수, 단위, 결측 처리는 Feature 사전에 기록하고 `feature_version`으로 고정한다.
   - Snapshot은 `(product_id, feature_version)`당 하나만 만들고 바꾸지 않는다.
2. **학습 라벨 (v1.3):** 최종 판정(`is_final`)이 있는 제품만 학습에 쓴다. MISSED, FAILED\_FINAL, REVIEW 대기 제품은 라벨이 없으므로 제외한다. REVIEW 후 수동 판정한 제품은 cutoff는 최초 촬영 시각, 라벨은 수동 판정을 쓴다.
3. **CatBoost와 데이터 분할 (v1.3):**
   - 학습 대상은 NG 여부(이진 분류)다.
   - 분할은 Lot을 최초 생산 시각순으로 정렬한 뒤, 누적 제품 수가 70%·85%에 닿는 지점의 Lot 경계에서 자른다. 같은 Lot은 한 구간에만 들어간다.
   - 데이터 생성기는 Lot을 짧게 만들고 주입 조건을 전 기간에 고루 분산한다. 구간별 NG 비율이 전체 대비 ±30%를 벗어나면 생성 파라미터를 조정한다. **(v1.6)** 조정은 결정적으로 한다. 시도 k의 seed는 seed×1000+k이고 최대 10회까지 시도하며, 시도와 위반 내용은 `dataset.params.split_adjust`에 기록한다. 같은 seed로 다시 만들면 같은 결과가 나와야 하기 때문이다.
   - 분할 결과는 `split_manifest`(Lot 목록과 hash)로 저장한다.
   - 지표는 PR-AUC, Recall, Precision, 혼동행렬이다. 임계값은 val에서 Recall 우선으로 고르고, test는 최종 평가에서 한 번만 쓴다.
4. **Isolation Forest:** 데이터셋 A로 학습한다. 임계값은 A에서 나온 이상 점수의 상위 백분위로 정한다.
5. **SHAP (v1.3):** test 세트 전체의 평균 |SHAP| 기준 Top N을 **원인 후보**로 표기한다. seed마다 데이터 생성부터 분할까지 전부 새로 한다. 대조군은 라벨 셔플을 20회 반복해 분포로 확인한다. 생성 규칙, 주입 변수, 주입 강도는 `dataset`에 기록한다.
6. **Ollama 리포트 (v1.3):**
   - Ollama의 structured output에 JSON Schema를 지정해 출력 형식을 강제한다.
   - 필드 참조(`{feature.humidity.shap}` 등)는 허용 목록과 정확히 일치해야 한다. 자유 서술에 숫자가 있으면 정규식으로 거부한다. 숫자, 단위, 기간은 서버 렌더러만 넣는다.
   - 문장마다 유형(관측/예측/가설)을 태그하고, 원인을 언급하는 문장은 "가설" 유형만 허용한다. SHAP 값과 원본 통계값은 다른 필드로 구분한다.
   - 검증에 실패하면 템플릿 리포트로 대체하고, 원본 응답과 실패 사유를 보존한다.
   - **NG/OK 비교 문구 (v1.6):** "높다·낮다·비슷하다" 같은 NG와 OK의 비교는 서버가 데이터로 만든 `{feature.X.direction}` 값으로만 쓴다. 숫자형은 평균과 방향(5% 이내면 비슷)을, 범주형은 최빈값이 같은지 다른지를 쓴다. LLM 입력에는 방향 단어를 주지 않는다(주면 LLM이 그대로 베껴 방향이 거꾸로 읽히는 문장을 만들었다). 자유 서술에 방향 단어(NG, OK, 대비, 보다, 높, 낮, 비슷, 차이 등)가 있으면 거부한다.
   - **한 문장 한 Feature (v1.6):** 한 문장에는 Feature를 하나만 쓴다. Feature 사이의 관계는 입력에 없으므로 지어낸 관계를 막기 위해서다. 언급 여부는 placeholder와 참조, 그리고 Feature의 한글 별칭으로 판단한다. NG와 OK 사이에 차이가 없는(같음·비슷) Feature로는 가설 문장을 쓸 수 없고 관측으로만 쓴다.
   - prompt\_version은 `report-v2`다. 1차 사람 검토의 부적합 사례(방향 모호, 같은 최빈값을 차이처럼 쓴 문장, 방향 누락, Feature 간 인과)는 위 규칙으로 막는다.
   - `report`에는 job\_run\_id, 입력 snapshot 목록의 hash, prompt\_version, LLM 모델과 양자화 버전, 원본 응답, 검증 오류, fallback 여부를 저장한다. 머리말에는 데이터셋, 분석 기간, 모델 버전, 실행 시각, "검증되지 않은 가설" 표시를 고정으로 넣는다.
7. **배치 실행 관리 (v1.3):**
   - `job_run`도 검사 Job과 같은 방식으로 Claim하고 lease와 fencing token(attempt\_no)을 둔다. 상태는 QUEUED → RUNNING → SUCCEEDED / FAILED다.
   - STALE은 "heartbeat가 만료된 상태"일 뿐 실패 확정이 아니다. heartbeat 갱신과 상태 변경은 모두 소유권을 조건으로 한 UPDATE다.
   - heartbeat 주기는 30초, STALE 판정은 5분이다(v1.5 확정).
   - 산출물은 run\_id별로 저장하고, 최신 결과를 가리키는 포인터도 소유권을 조건으로 갱신한다.
   - APScheduler는 `max_instances=1`, `coalesce=True`, `misfire_grace_time`을 설정한다.
8. **버전과 계보 (v1.3):**
   - `model_registry`는 추가만 가능하고 수정할 수 없다. artifact 경로와 SHA-256, class map, 전처리 설정, 입력 Feature 목록·순서·타입, 하이퍼파라미터, class weight, 학습 데이터 버전과 split manifest, 평가 결과, 코드 commit, 환경 hash(라이브러리 버전)를 저장한다.
   - `threshold_config`는 model\_id에 묶어 class map과 맞는지 검증한다.
   - prediction은 model\_id와 snapshot\_id를 참조하고, 두 쪽의 feature\_version이 같은지 검증한다.
9. **범위:** 파일럿은 배치 분석만 구현한다. "배치와 실시간이 같은 Feature 함수를 쓴다"는 향후 확장 원칙이다.

**v1.4 추가 규칙**

- **시간 기준을 모든 원천에 적용:** 센서값과 공정 파라미터는 `event_ts ≤ cutoff AND received_ts ≤ cutoff`, 설비 상태와 정비 이력은 발생 시각과 기록 시각이 모두 cutoff 이전, Alert는 `start_ts ≤ cutoff AND detected_at ≤ cutoff`인 것만 쓰고 구간은 cutoff에서 자른다. 이렇게 하면 검사 이후에 생긴 Alert가 Feature에 섞이지 않는다.
- **표본 부족과 측정 주기 차이:** Feature마다 구간 안의 최소 표본 수를 정한다. 표본이 부족하면 값을 NULL로 두고(CatBoost가 결측을 처리), 표본 충족률을 별도 Feature로 함께 둔다. 측정 주기가 다른 원천은 각자의 주기 그대로 집계하고 보간하지 않는다.
- **늦게 도착한 데이터와 정정:** 수신 시각 조건 때문에 늦게 도착한 데이터는 해당 Snapshot에 들어가지 않는 것이 의도한 동작이다. Feature 정의가 잘못됐을 때는 기존 Snapshot을 고치지 않고 새 `feature_version`으로 다시 만든다.
- **분할 비율 허용 범위:** Lot 경계로 자르면 목표 비율(70/15/15)에서 ±5%p까지 허용하고, 벗어나면 생성 파라미터(Lot 크기)를 조정한다. 같은 설비와 공급업체가 학습·테스트 양쪽에 나오는 것은 의도한 구조다. 이 평가는 시간이 흘러도 성능이 유지되는지만 보여주며, 새 설비나 실제 라인으로의 일반화는 보여주지 못한다.
- **상관된 Feature:** 상관계수 |r| > 0.8인 Feature는 묶어서 SHAP 값을 함께 보고한다. 라벨 셔플 20회는 통계적 유의성 검정이 아니라 파이프라인이 우연한 패턴을 잡지 않는지 보는 대조 확인이다.
- **리포트 근거 규칙:** "가설" 문장은 SHAP Top N에 든 Feature를 근거 참조로 하나 이상 포함해야 통과한다. 근거 참조가 없는 가설 문장은 제거한다. 검증을 통과한 리포트도 검수 때 20건을 사람이 평가 기준표(데이터와 일치하는지, 인과를 단정하지 않는지)로 확인한다.

**v1.5 추가 규칙**

- **Snapshot 대상:** AI 검사 기록(`captured_at`)이 있는 제품만 대상으로 한다. `feature_snapshot.cutoff_ts`는 NOT NULL이다. `route_violation`이 표시된 제품은 제외한다.
- **원천별 cutoff 비교 컬럼** (모든 시각 컬럼은 NOT NULL):

| 원천 | 발생 시각 | 인지 시각 | 구간 처리 |
| --- | --- | --- | --- |
| sensor\_reading | event\_ts | received\_ts | 공정 구간 \[in\_ts, min(out\_ts, cutoff)\] 안의 값 |
| process\_param | event\_ts | received\_ts | 위와 같음 |
| maintenance\_log | ts | recorded\_at | 둘 다 cutoff 이전 |
| alert | start\_ts | detected\_at | \[start\_ts, min(end\_ts, cutoff)\]로 자름 |
| product\_process | in\_ts | in\_ts (시뮬레이터가 즉시 기록) | in\_ts < cutoff인 방문만 |

- **경로 불일치:** 예상하지 못한 설비에서 처리되면 경고로 표시한다. 필수 공정 누락, 순서 변경, 같은 공정 중복 방문은 `route_violation`으로 표시하고 파일럿 분석에서 제외한다.
- **결측 편향:** Lot별·기간별 결측률을 검수 때 보고한다. 생성기는 결측 발생을 불량 라벨과 연관시키지 않는다. 표본 충족률 Feature가 SHAP 상위에 오면 경고한다. 최소 표본 수는 metric의 측정 주기와 구간 길이로 구한 기대 표본 수의 50%로 둔다(v1.5 확정).
- **묶음 단위 SHAP 판정:** 상관된 Feature를 묶어 볼 때는 주입 변수가 든 묶음이 Top 3 안에 들면 합격으로 본다.
- **모델 평가 기록:** 평가 결과는 `model_registry`가 아니라 `model_evaluation`(추가만 가능)에 남긴다. test 평가는 모델당 1건만 허용한다.
- **결과 화면 고지:** 분석 결과 화면에 "같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증"이라고 표시한다. 주입 조건이 기간에 고르게 퍼진 데이터에서도 시간순으로 나누는 이유는 실제 운영과 같은 평가 절차(과거로 학습하고 미래로 평가)를 검증하기 위해서다.

## 5. DB 스키마 (핵심 테이블)

| 구분 | 테이블 | 주요 컬럼 |
| --- | --- | --- |
| 마스터 | `equipment`, `supplier` | 데이터셋끼리 공유 (dataset\_id 없음). 파일럿 기간에는 처음 seed한 뒤 수정하지 않음 |
| 자재 (v1.4) | `material_lot` | lot\_id, dataset\_id, supplier\_id, grade, 생성 조건 (데이터셋별 사실 데이터) |
| 마스터 (불변) | `route_version`, `route_step` | route\_version\_id, step\_no, 후보 equipment\_id(여러 개 가능), created\_at, 변경 사유 |
| 마스터 | `metric_catalog` | metric, unit, dtype, min\_value, max\_value, 최소 표본 수 |
| 생산 컨텍스트 | `product` | product\_id, dataset\_id, route\_version\_id, lot\_id, line, shift, created\_at |
| 공정 이력 | `product_process` | process\_instance\_id(PK), product\_id, equipment\_id, step\_no, visit\_seq, status(IN\_PROGRESS/DONE), in\_ts, out\_ts |
| 이벤트 | `outbox_event` | event\_id(PK), aggregate\_id, event\_type, payload, created\_at, published\_at, publish\_attempts, last\_error |
| 검사 작업 | `inspection_job` | job\_id, event\_id(UNIQUE), product\_id, dataset\_id, state, error\_code, attempt\_no, locked\_by, lease\_until, retry\_count, capture\_started\_at, frame\_acquired\_at, dwell\_end\_ts, updated\_at |
| 비전 | `inspection` | inspection\_id, job\_id, product\_id, dataset\_id, method(AI/MANUAL), result(OK/NG/REVIEW), is\_final, image\_path, image\_sha256, image\_size, image\_status(OK/MISSING/CORRUPT), brightness, blur\_score, model\_id, threshold\_version, camera\_config\_id, captured\_at, inferred\_at, operator, reason, decided\_at, prev\_inspection\_id |
| 비전 | `defect` | inspection\_id, class, bbox, score |
| 설정 | `threshold_config` | version, model\_id, class별 ng\_th·review\_th·severity, 적용 시작 시각, 변경자, 변경 사유 |
| 설정 | `camera_config` | version, device\_id, 해상도, FPS, 노출, 초점, 조명, ROI, 적용 시작 시각 |
| 원본 메시지 | `mqtt_message` | msg\_id(PK), dataset\_id, topic, payload(JSONB), payload\_hash, event\_ts, received\_ts |
| 원본 메시지 | `mqtt_message_conflict`, `message_quarantine` | 충돌 payload 원본 / 격리 사유와 원본 / 운영자 확인자·시각·조치 |
| 시계열 | `sensor_reading` | msg\_id, metric, dataset\_id, equipment\_id, event\_ts, received\_ts, value, quality\_flag |
| 시계열 | `process_param` | msg\_id, param, dataset\_id, equipment\_id, event\_ts, received\_ts, set\_value, actual\_value, quality\_flag |
| 설비 | `maintenance_log` | dataset\_id, equipment\_id, ts, recorded\_at, type |
| 판정 | `alert` | alert\_id, dataset\_id, equipment\_id, start\_ts, end\_ts(NULL이면 진행 중), detected\_at, rule, rule\_version, metric |
| 판정 | `product_alert` | product\_id, alert\_id (PK), rule\_version, tagged\_at, job\_run\_id |
| 분석 | `feature_snapshot` | snapshot\_id, product\_id, feature\_version, cutoff\_ts, features(JSONB), job\_run\_id |
| 분석 | `prediction` | model\_id, snapshot\_id, score, shap\_top, job\_run\_id |
| 분석 | `report` | job\_run\_id, dataset\_id, 기간, input\_hash, prompt\_version, llm\_model, raw\_response, validation\_errors, fallback\_used, body, 사람 검토 결과 |
| 모델 | `model_registry` | 4.3-8 항목 전체 |
| 비전 데이터 | `vision_sample`, `vision_image`, `annotation_version`, `split_manifest` | 원본 샘플 ID / 이미지 ID·샘플 ID·촬영 세션·각도·원본 이미지 ID(증강본) / 라벨 export 파일 hash·승인 상태 / 구간별 ID 목록·hash |
| 관리 | `dataset`, `job_run`, `process_heartbeat`, `backup_log` (v1.4) | seed·생성 규칙·주입 변수·강도·지연 분포·생성기 버전 / state, attempt\_no, lease\_until, heartbeat\_at, run\_id / process, pid, heartbeat\_at / 백업 대상·시각·크기·hash·결과 |

- 마스터 테이블은 데이터셋끼리 공유하고, `dataset_id`는 사실(fact) 테이블에만 둔다. 파티셔닝은 하지 않고 `(dataset_id, equipment_id, event_ts)` 복합 인덱스만 둔다.
- **제약 조건 (v1.3):** 실제 DDL은 구현 단계에서 이 목록을 기준으로 작성한다.
  - `inspection`: `result`는 NOT NULL이고 OK/NG/REVIEW 중 하나, `method`는 AI/MANUAL 중 하나다. `is_final`이면 `result`는 OK 또는 NG여야 한다. `UNIQUE(product_id) WHERE is_final`. AI 판정은 `job_id`가, MANUAL 판정은 `operator`·`reason`·`prev_inspection_id`가 반드시 있어야 한다.
  - `product_process`: `UNIQUE(product_id, step_no, visit_seq)`. IN\_PROGRESS이면 `out_ts IS NULL`, DONE이면 `out_ts IS NOT NULL AND out_ts >= in_ts`. 제품당 진행 중 공정은 1건(`UNIQUE(product_id) WHERE status = 'IN_PROGRESS'`).
  - `inspection_job`: CAPTURING 이후 상태면 `capture_started_at`이, FAILED 계열이면 `error_code`가 반드시 있어야 한다.
  - `sensor_reading`, `process_param`: `(msg_id, dataset_id)` → `mqtt_message(msg_id, dataset_id)` 복합 FK로 원본과 데이터셋 일치를 강제한다. UNIQUE는 각각 `(msg_id, metric)`, `(msg_id, param)`이다.
  - `product_alert`: PK `(product_id, alert_id)`와 양쪽 FK.
  - `feature_snapshot`: `UNIQUE(product_id, feature_version)`.
  - `model_registry`, `route_version`, `route_step`: 수정·삭제를 막는다(권한 회수 또는 trigger).
- **이미지 정합성 (v1.3):** 상태의 원본은 DB, 이미지 내용의 원본은 파일이다. 점검 Job은 양방향으로 도는데, lease가 살아 있는 Job의 파일과 10분 유예 안의 임시 파일은 제외한다. 격리하거나 삭제하기 전에 DB 참조와 Job 상태를 다시 확인한다. DB 참조가 없는 파일은 격리 폴더로 옮기고, 파일이 없는 레코드는 오류로 표시한다.

**v1.4 추가 제약**

- `inspection_job`: 모든 상태 갱신은 `attempt_no`, `locked_by` 일치와 `lease_until > now()`를 조건으로 한다. `frame_acquired_at`이 있으면 `frame_acquired_at ≥ capture_started_at`이어야 한다.
- `inspection`: `image_status <> 'OK'`인 행은 학습용 뷰와 검수 집계 뷰에서 제외한다.
- 감사 성격의 테이블(`inspection`의 MANUAL 행, `threshold_config`, `camera_config`, `message_quarantine` 처리 기록, `backup_log`)은 애플리케이션 계정에서 UPDATE와 DELETE 권한을 회수해 추가만 가능하게 한다.
- 계획 경로와 실제 이력의 일치는 DB 제약이 아니라 점검 Job이 비교해 표시한다. 파일럿은 분기 없는 직선 경로만 다룬다.

**v1.5 스키마 변경**

- `inspection.image_status`를 삭제하고 `image_check`(inspection\_id, checked\_at, status OK/MISSING/CORRUPT, sha256, job\_run\_id)를 추가한다. 추가만 가능하며, 최신 상태는 뷰 `v_image_status`로 조회한다.
- `mqtt_message`에 `UNIQUE(msg_id, dataset_id)`와 `source`(MQTT/BULK)를 추가한다.
- `model_evaluation`(model\_id, split, 지표, 임계값, evaluated\_at)을 추가한다. test는 `UNIQUE(model_id) WHERE split = 'test'`.
- `inspection_job_event`(상태 전이 이력, 추가만 가능)를 추가한다.
- `camera_config`의 PK는 `camera_config_id`이고 `latency_ms`를 추가하며 추가만 가능하다. `threshold_config`도 PK를 `threshold_config_id`로 둔다.
- `prediction`은 PK `prediction_id`와 `UNIQUE(model_id, snapshot_id, job_run_id)`, `report`는 PK `report_id`. 최신 결과는 "마지막으로 SUCCEEDED된 run" 기준 뷰로 조회한다.
- `product_process`에 `resume_count`, `product`에 `route_violation`, `process_heartbeat`에 `status`(STARTING/READY/STOPPING)를 추가한다.
- 전체 DDL 초안은 별도 파일 `pilot_schema_v1_5.sql`로 관리한다.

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

비전 데이터는 **원본 샘플 단위로 묶어서** train/val/test로 나눈다. 같은 샘플을 여러 각도에서 찍은 사진은 한 세트에만 들어가고, 증강은 분할한 뒤에 하며 증강본은 원본 image\_id를 참조한다. 샘플, 이미지, 라벨 버전, split manifest는 5장의 비전 데이터 테이블로 추적한다. 학습 데이터 로더는 manifest에 있는 이미지만 읽도록 하고 이를 테스트로 확인한다. (v1.3)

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
4. ~~검수 기준 확정과 승인 주체~~ → v1.5에서 결정 (12장 승인 주체와 기준 변경 규칙)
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

## 11. Phase 0 PoC 기준 (v1.5 확정)

구현에 들어가기 전에 사내 PC(GTX 1650 Ti 4GB, RAM 16GB)에서 측정한다. 아래 수치는 v1.5에서 확정했다. 바꿀 때는 12장의 기준 변경 규칙을 따른다.

### 11.1 RT-DETR-R18 학습

| 항목 | 기준 설정 | 통과 기준 |
| --- | --- | --- |
| 입력 해상도 / 배치 | 640×640, 배치 4. 안 되면 배치 2 + Gradient Accumulation(유효 배치 8) | 최대 VRAM 3.5GB 이하 |
| 메모리 절감 | ~~Mixed Precision(AMP) 적용~~ → **(v1.6)** fp32 + gradient clip 0.1. GTX 16 계열은 fp16 autocast에서 첫 step부터 box가 NaN이 된다. fp32로도 최대 VRAM 2.7GB라 기준 안이다. 그래도 넘치면 512×512로 낮춤 | OOM 없이 1 epoch 완료 |
| 학습 시간 | 샘플 사진 약 1,000장 기준 | 전체 학습이 12시간 안에 끝남 |

### 11.2 RT-DETR-R18 추론 (P2 상주)

| 항목 | 통과 기준 |
| --- | --- |
| 상주 VRAM | 1.5GB 이하. **(v1.6)** torch `max_memory_reserved` 기준으로 측정 |
| 지연 시간 | 장당 p95 300ms 이하 (전처리 포함) |
| 이벤트 수신부터 DB 반영까지 | p95 1초 이하 |
| 처리량 | 초당 2장 이상 |

### 11.3 CPU LLM (Ollama + Qwen3 4B 4-bit)

| 항목 | 통과 기준 |
| --- | --- |
| GPU 미사용 확인 (v1.3) | Ollama 서버를 `CUDA_VISIBLE_DEVICES`를 비운 상태로 실행(**v1.6** Windows: `CUDA_VISIBLE_DEVICES=-1`, `OLLAMA_VULKAN=0`). LLM 실행 중 nvidia-smi에 Ollama 프로세스가 없고, 실행 전후 GPU 메모리·사용률에 변화가 없음 |
| 모델 로딩 | 60초 이하 |
| 리포트 1건 생성 | 3분 이하 |
| 메모리 | Windows 전체 사용량 최대 14GB 이하(2GB 이상 여유). 프로세스별 working set도 함께 기록 |
| 다른 프로세스 영향 | 같은 입력·같은 부하의 baseline 대비, LLM 실행 중 P2 추론 p95 증가 20% 이하. **(v1.6)** 이 조건은 요청 옵션 `num_thread=1`일 때만 만족한다(측정 +10.1%, 리포트 1건 124초) |
| 언로드 후 | 메모리가 실행 전 수준 ±10%로 돌아옴 |

### 11.4 장시간 운영

- 모든 프로세스와 시뮬레이터를 2시간 연속 실행해 프로세스 비정상 종료 0건, 메모리 증가 10% 이하를 확인한다. **(v1.6)** Windows에서는 메모리를 private bytes로 판정한다. working set은 OS가 페이지를 회수하면 줄어들어 누수를 판정하는 근거로 약하다.

### 11.5 모델 전환 규칙

- 11.1이나 11.2를 통과하지 못하면 D-FINE-S, 그다음 YOLOX-S 순서로 같은 test 세트에서 비교한다.
- 비교 순서는 ① 라이선스(Apache 2.0 등 허용 라이선스만), ② NG Recall, ③ 추론 지연, ④ 유지보수 상태(최근 12개월 안에 릴리스가 있는지)다.
- 11.3을 통과하지 못하면 Qwen3 1.7B로 낮추고, 그래도 안 되면 템플릿 리포트만 쓴다.

## 12. 파일럿 검수 기준 (v1.5 확정)

| 영역 | 항목 | 측정 정의 (v1.3) | 합격 기준 |
| --- | --- | --- | --- |
| 기능 | A/B 시연 시나리오 | 시연 시나리오를 처음부터 끝까지 실행 | 각각 3회 연속 성공 |
| 정합성 | 검사 이벤트 처리 | 분모: Outbox에서 발행된 고유 event\_id 수. 보고: 수신 Job 수, DONE·MISSED·FAILED\_FINAL 수 | 모든 event\_id가 Job으로 존재(100%), 모든 Job이 종료 상태에 도달(100%), 장애 주입이 없는 구간의 DONE 비율 99% 이상 |
| 정합성 | 센서 메시지 적재 | Publisher의 고유 msg\_id 발행 카운터와 DB의 고유 msg\_id 수 비교. 충돌·격리 건수 보고 | 정상 구간 누락 0, 중복 적재 0 |
| 정합성 | 최종 판정 | 제품별 `is_final` 건수 집계. REVIEW 대기 건수 보고 | 2건 이상인 제품 0 |
| 정합성 | 이미지-DB | 활성 lease와 10분 유예 대상을 제외하고 양방향 점검 | 고아 파일 0, 고아 레코드 0 |
| 정합성 | Alert 태깅 | 특정 시점으로 고정한 뒤 독립 검증 SQL로 다시 계산. **(v1.6)** 고정 시점(asof) 전에 끝난 Alert만 비교한다(진행 중인 Alert는 재태깅으로 바뀐다) | 100% 일치 |
| 성능 | 비전 (더미 샘플 test 세트) | NG Recall·Precision은 이미지 단위(NG 결함을 하나라도 검출하면 NG), AP50은 객체 단위(IoU 0.5). class별 test 원본 샘플과 객체 수를 함께 보고. 최소 표본은 class별 원본 샘플 10개, 객체 30개 | NG Recall 0.90, Precision 0.80, class별 AP50 0.60. 최소 표본에 못 미치는 class는 지표를 보고만 하고 합격 판정에서 뺀다. 화면에 "실물 더미 샘플 내 기능 검증" 표시 (**v1.6** 대체 데이터를 쓰면 "NEU-DET 대체 데이터 기능 검증") |
| 성능 | 추론 지연 | 모델 로딩과 warm-up 20장을 제외하고 500장 측정. p50·p95·p99·최대값 기록 | 11.2 기준 |
| 성능 | 종단 간 지연 | P2의 이벤트 수신 시각부터 inspection 커밋 시각까지. 처리량은 단일 Worker 기준이며 큐 대기 시간 포함 | p95 1초 이하, 초당 2장 이상 |
| 성능 | 배치 분석 | 데이터셋 B 전체 기준 Feature → CatBoost → SHAP | 30분 이내, 5회 실행 중 실패 0 |
| 분석 | 패턴 검출 (기능 검증) | seed마다 생성부터 분할까지 새로 수행. test 전체의 평균 abs(SHAP) 기준 Top 3 (상관 묶음은 4.3 v1.5 묶음 단위 판정) | seed 5개 모두 주입 변수(또는 주입 변수가 든 묶음)가 Top 3 안에 포함 |
| 분석 | 대조군 | 라벨 셔플 20회 반복 | PR-AUC 평균이 기저 불량률 ±0.05 이내, 최댓값이 원래 모델보다 낮음 |
| 재현성 | 데이터 재생성 | 같은 seed·같은 환경으로 재생성 | 데이터셋과 split manifest의 hash 일치 |
| LLM | 출력 검증 | 리포트 20건. Schema 위반, 허용 외 참조, 자유 서술 속 숫자, 가설 외 문장의 인과 단정을 각각 검사 | 위반이 화면에 그대로 노출된 경우 0, 위반 시 템플릿 대체 100%, 원본 응답 보존 |
| 안정성 | 연속 운영 | 2시간 연속 실행, 제품 약 5초 간격(약 1,440건) | 비정상 종료 0, 자동 재시작 시 데이터 유실 0 |
| 안정성 | 장애 주입 | 아래 표 | 각 시나리오의 기대 결과 충족 |

**장애 주입 테스트 (v1.3)**

| 시나리오 | 기대 결과 |
| --- | --- |
| 시뮬레이터를 DB 커밋 직후 강제 종료 | 재시작 후 Outbox가 재발행, 이벤트 누락 0 |
| P1 강제 종료 | ACK하지 않은 메시지가 재전달되고 누락·중복 0 |
| P2를 캡처 중 강제 종료 | lease 만료 후 재개 또는 MISSED, 이전 Worker의 쓰기는 거부 |
| 브로커 재시작 | 영속 세션의 대기 메시지 유지 |
| DB 30초 중단 | ACK 보류 후 재전달, 적재 누락 0 |
| 카메라 분리 | CAM\_DISCONNECTED 기록, 다른 프로세스 영향 없음 |
| 디스크 잔여 용량 부족 | 저장 실패가 FAILED로 기록되고 고아 파일 없음 |
| 배치 Worker 일시 정지 후 재개 | STALE 후 새 run 시작, 이전 run의 쓰기는 거부 |
| 중복 이벤트 주입 | Job 1건만 생성 |
| 지연 메시지 주입 (received\_ts > cutoff) | 해당 값이 Feature에서 제외 |
| 시뮬레이터 지연·누락 모드 | MISSED와 FAILED가 100% 기록 |

**v1.4 추가 검수 항목**

| 영역 | 항목 | 측정 정의 | 합격 기준 |
| --- | --- | --- | --- |
| 안정성 | 8시간 연속 운영 (권장) | 2시간 항목과 같은 조건으로 업무 하루(8시간) 실행. 1시간마다 프로세스별 메모리와 DB 크기 기록 | 비정상 종료 0, 프로세스별 메모리가 시작 대비 20% 넘게 계속 증가하지 않음. **(v1.6)** Windows에서는 private bytes 기준 |
| 백업 | 백업과 복구 | 매일 백업 후 `backup_log` 확인. 검수 때 빈 PC나 빈 DB에 한 번 복구 | 복구 후 검사·분석 이력 건수와 이미지 hash가 원본과 일치 |
| 비전 | 지표 신뢰구간 | NG Recall·Precision에 Wilson 95% 신뢰구간을 함께 보고 | 점 추정치가 기준을 넘고 신뢰구간을 함께 기록. 통계적 성능 보장이 아니라 기능 검증임을 명시 |
| LLM | 사람 검토 | 검증을 통과한 리포트 20건을 평가 기준표로 확인(데이터와 일치, 인과 단정 없음, 근거 참조 존재). **(v1.6)** 20건은 서로 다른 입력(데이터셋) 20개에서 나온 출력이어야 한다. LLM이 temperature 0이라 같은 입력이면 같은 출력이 나오므로, 원본 응답 hash로 서로 다른지 확인한다. 데이터 일치는 test 데이터의 NG·OK 통계와 대조한다. 가능성 표현이라도 입력에 없는 인과 관계를 주장하면 "인과 단정"으로 본다 | 부적합 판정 0건 |
| 정합성 | 이력 데이터 적재 | A/B 일괄 적재 후 생성기가 만든 건수와 DB 건수 비교 | 일치, 격리 0건 |

**v1.4 추가 장애 주입 테스트**

| 시나리오 | 기대 결과 |
| --- | --- |
| P2를 일시 정지해 lease를 만료시킨 뒤 재개 (다른 Worker가 가져가기 전) | 이전 Worker의 DB 쓰기 거부 |
| 이전 Worker가 lease 만료 후 파일 rename | 새 시도의 파일과 섞이지 않고, 점검 Job이 이전 파일을 격리 |
| 프레임을 dwell 종료 뒤에 받도록 지연 주입 | MISSED 기록, 해당 프레임 미사용 |
| 확정 이미지 파일 삭제·변조 | 점검 Job이 MISSING/CORRUPT 표시, 학습·지표에서 제외 |
| cutoff 이후에 감지된 Alert | Feature에서 제외 |

**v1.5 추가 검수 기준**

- **합격 조건:** 파일럿 합격은 2시간 연속 운영 통과가 기준이다. 8시간을 실시하지 않았거나 통과하지 못하면 결과 보고서에 "장시간 운영 미검증" 제한 사항을 명시한다. 8시간 운영에서는 메모리와 함께 DB 크기와 디스크 사용량 증가도 기록한다.
- **추가 장애 주입:** 생산 시뮬레이터를 공정 진행 중에 강제 종료한 뒤 재기동하면 남은 IN\_PROGRESS가 0건이고 이벤트가 중복되지 않아야 한다. 임계값이 빠진 class가 있으면 P2가 READY가 되지 않아야 한다. 잘못된 prev\_inspection\_id로 MANUAL 판정을 시도하면 거부돼야 한다. 백업 도중 중단하면 불완전한 백업으로 판정돼야 한다.

모든 측정의 원시 로그는 제출물에 포함한다.

**제출물:** 설계서, 코드 저장소, 라이선스 대장, Phase 0 PoC 결과서, 시연 시나리오, 검수 결과표

**승인 주체 (v1.5):** 파일럿 담당자(@yunnhho)가 비전·분석·정합성·운영 안정성 전 영역을 승인한다. 파일럿 합격은 실제 라인 적용 승인이 아니며, 라인 적용은 13장 게이트를 별도로 통과해야 한다. NG 사람 확인, OK 표본 재검사, 오판 추적·회수의 책임 부서는 13장 게이트에서 정한다.

**기준 변경 규칙 (v1.5):** 11·12장의 수치를 바꿀 때는 측정 결과를 근거로 설계서 버전을 올리고, 반영 내역 장에 변경 전·후 값과 사유를 남긴다. 측정을 끝낸 뒤에 기준을 낮춰 합격시키는 변경은 결과 보고서에 제한 사항으로 함께 적는다.

## 13. 범위 외 항목과 실제 라인 적용 게이트 (v1.2)

| 항목 | 제외 사유 | 파일럿에서 허용하는 영향 | 실제 라인 적용 전 필수 조건 |
| --- | --- | --- | --- |
| 고가용성 백업·복구 (v1.4) | 매일 백업만 수행 | 최대 하루치 데이터 손실 가능 | RPO/RTO 정의, 실시간 복제 또는 주기 단축 |
| MQTT 브로커 고가용성 | PC 1대 구성 (persistence는 적용) | 브로커 장애 동안의 메시지는 Outbox가 재발행하거나 누락 탐지로 기록 | 브로커 이중화 또는 클러스터 |
| 센서 ID·교정 이력 | 센서가 시뮬레이터임 | 없음 | 센서 ID, 교정 버전 관리와 연동 |
| 정식 인증·권한 | 사내망 단일 PC 시연 | 작업자명을 스스로 입력하므로 본인 확인은 안 됨 | 로그인, 역할별 권한, 감사 로그 보호 |
| 과거 Alert 매핑 이력 | 재계산 시 최신 결과만 유지 | 이전 리포트의 태깅 상태는 재현 불가 | 매핑 버전 또는 유효기간 관리 |
| 외부 배포 라이선스 | 사내 시연 전용 | 없음 | 배포 형태별 법무 검토 |
| MES/PLC 연동 | 시뮬레이터로 대체 | 제품 ID가 실제 제품과 무관 | MES에서 제품 ID와 공정 이력 수신 |
| 재작업·재진입·분기 공정 | 스키마와 제약만 지원 | 해당 시나리오는 시연하지 않음 | 재작업 흐름, 분기 경로, Feature 방문 선택 규칙 테스트 |
| 실시간 Feature·예측 | 배치만 구현 | 실시간 불량 예측 경고 없음 | 실시간 경로 구현 |
| 물리적 재촬영·OK/NG 재판정 | REVIEW만 같은 이미지로 재판정 | AI가 낸 OK/NG 오판은 정정할 수 없음 | 재투입 공정 이력과 정정 워크플로 설계 |
| AI 오판 대응 (v1.4) | 파일럿은 출하를 결정하지 않음 | 없음 | NG는 사람이 최종 확인하고, 일정 비율의 OK는 표본 재검사하는 운영 원칙. 오판 발견 시 추적·회수 절차 |

**실제 라인 전환 시 재사용과 신규 개발 (v1.4)**

| 구분 | 항목 |
| --- | --- |
| 그대로 재사용 | DB 스키마(product·product\_process 구조), inspection\_job 상태 관리, MQTT 수신·멱등 처리, Feature Snapshot·모델 레지스트리·리포트 검증 파이프라인 |
| 교체 | 생산·센서 시뮬레이터를 MES/PLC 연동 어댑터로 교체. 어댑터가 product, product\_process, outbox\_event를 같은 방식으로 기록하면 DB 구조 변경 없이 연동 가능 |
| 신규 개발 | 실제 제품 데이터로 비전 재학습, 인증·권한, 고가용성, 재작업·정정 워크플로, 실시간 예측 경로, 센서 교정 관리 |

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

## 15. 3차 설계 검토 반영 내역 (v1.3)

| 지적 | 반영 |
| --- | --- |
| DB 커밋과 MQTT 발행의 이중 쓰기 (C-3.1) | 4.1-1·2 Outbox |
| ACK 순서와 세션 (C-3.2) | 4.2 커밋 후 수동 ACK, MQTT 5, 고정 Client ID, 보장 계층 |
| 검사 Job 동시 Claim (C-3.3) | 4.1-4 SKIP LOCKED, lease, fencing token |
| MISSED 경계 (C-3.4) | 4.1-5 CAPTURING, error\_code, MISSED/FAILED 구분 |
| 파일과 DB의 원자성 (C-3.5) | 4.1-7, 5장 이미지 정합성 |
| job\_run STALE 후 쓰기 차단 (C-3.6) | 4.3-7 |
| CHECK 제약과 최종 판정 (C-3.7, G-Q1·Q2) | inspection.status 삭제, 5장 제약, 감사 컬럼, REVIEW만 재판정 |
| product\_process 갱신 주체 (G-Q3) | 4.1-1 시뮬레이터만 기록 |
| route 불변성 (C-3.8) | 5장 route\_version |
| 공정 이력 제약 (C-3.9) | 5장 제약 |
| Feature 구간과 cutoff (C-3.10·3.11, G-Q4) | 4.3-1·2 수신 시각 조건 포함 |
| 원본 메시지 계보 (C-3.12) | 4.2 Topic의 dataset, 5장 복합 FK, 충돌·격리 테이블 |
| Alert 태깅 키 (C-3.13) | 4.2, 5장 PK |
| 분할과 재현성 (C-3.14, G-Q6) | 4.3-3 Lot 단위 시간순 분할, split\_manifest |
| 비전 데이터 계보 (C-3.15) | 5장 비전 데이터 테이블, 7장 |
| 모델 레지스트리 (C-3.16) | 4.3-8 |
| LLM 출력 계약 (C-3.17, G-Q5) | 4.3-6 |
| 센서 품질 (C-3.18) | 4.2 metric\_catalog, quality\_flag, 격리 |
| 측정 정의와 표본 (C-3.19·3.20, G-Q8) | 11.3, 12장 측정 정의와 장애 주입 테스트 |
| SHAP 대조군 (C-3.21) | 4.3-5, 12장 |
| 카메라·이미지 품질 (C-3.22) | 4.1-6, 5장 camera\_config |
| 프로세스 감독 (C-3.23) | 3장 |
| 접근 통제 (C-3.24) | 1·3장, 13장 게이트 |
| Ollama CPU 격리 (G-Q7) | 3장과 11.3 서버 단위 격리 |

## 16. 4차 설계 검토 반영 내역 (v1.4)

G 문서의 Q1·Q2·Q7(5장 스키마와 15장 누락)은 v1.3 작성 도중의 버전을 검토해서 생긴 지적이며, 최종 v1.3에는 이미 반영돼 있었다.

| 지적 | 반영 |
| --- | --- |
| lease 만료 후 이전 Worker의 파일 rename (G-Q3) | 4.1-7 시도별 파일명, 소유권 조건부 경로 기록 |
| P2 동시 처리 수준 (G-Q4) | 3장 v1.4 운영 규칙 |
| Alert 기반 Feature의 미래 정보 (G-Q5) | 4.2 detected\_at, 4.3 v1.4 시간 기준 |
| 고속 재생 시 격리 오작동 (G-Q6) | 1장, 4.2 이력 데이터는 DB 직접 적재, 격리는 실시간 스트림에만 적용 |
| 자원 경합 제어 (C-Q1) | 3장 프로세스 우선순위 |
| 단일 PC 복구 (C-Q2) | 3장 재기동 순서와 정합성 점검 |
| 프레임 취득 시각 (C-Q3·Q4) | 4.1-5 frame\_acquired\_at 기준 |
| OK/NG/REVIEW 판정 규칙 (C-Q5) | 4.1-8 ng\_th·review\_th·severity, 최악값 |
| 비전 표본 신뢰도 (C-Q6) | 12장 Wilson 신뢰구간 |
| 분기 공정과 경로 일치 (C-Q7) | 5장 route\_step 후보 설비, 점검 Job |
| Lot의 데이터셋 귀속 (C-Q8) | 5장 material\_lot에 dataset\_id |
| 충돌·순서 뒤바뀜 (C-Q9) | 4.2 v1.4 처리 절차 |
| lease 만료 후 미회수 상태, 재시도 횟수 정의 (C-Q10) | 4.1-4·10 |
| 이미지 손상·삭제 (C-Q11) | 4.1-11 image\_status |
| 센서 결측·측정 주기 (C-Q12) | 4.3 v1.4 최소 표본 수와 충족률 |
| 시간 기준의 적용 범위 (C-Q13) | 1장, 4.3 v1.4 |
| 분할 비율과 일반화 한계 (C-Q14) | 4.3 v1.4 |
| SHAP 상관·셔플 해석 (C-Q15) | 4.3 v1.4 |
| 검증 통과 리포트의 사실성 (C-Q17) | 4.3 v1.4 근거 규칙, 12장 사람 검토 |
| 감사 이력 보호·네트워크 접근 (C-Q19) | 1장, 5장 v1.4 제약 |
| 2시간 운영의 충분성 (C-Q20) | 12장 8시간 권장 |
| 백업 (C-Q21) | 1·3장 매일 백업, 12장 복구 시험 |
| 실제 라인 전환 (C-Q22) | 13장 재사용·신규 개발 표, AI 오판 대응 원칙 |

이미 반영돼 있던 항목: MISSED 제품의 cutoff(4.3-2, 학습 제외), Alert와 불량의 추적(product\_alert와 최종 판정 JOIN), Windows에서의 GPU 차단 검증(11.3, 효과가 없으면 모델 파일에 num\_gpu 0 고정), 승인 주체(9장 미결정).

## 17. 5차 설계 검토 반영 내역 (v1.5)

v1.4에 대한 C 질문서(Q1~Q18)와 G 질문서(Q1~Q7)를 반영했다. 스키마 변경은 `pilot_schema_v1_5.sql`에 DDL로 옮겼다.

| 지적 | 반영 |
| --- | --- |
| `mqtt_message` 복합 FK의 UNIQUE (C-Q1) | 4.2 v1.5 복합 FK, 5장 v1.5 스키마 변경 |
| `camera_config` 참조 키 (C-Q2) | 5장 `camera_config_id` PK, 추가만 가능 |
| 분석 결과 PK·중복 방지 (C-Q3) | 5장 `prediction` UNIQUE, 최신 결과 뷰 |
| 직접 적재와 원본 메시지 FK (C-Q4, G-Q2) | 4.2 v1.5 일괄 적재의 원본 메시지, `source` MQTT/BULK |
| 제품 이벤트 Topic·Payload (C-Q5) | 4.1 v1.5 제품 이벤트 규격 |
| 계획 경로와 실제 이력 불일치 (C-Q6) | 4.3 v1.5 경로 불일치, 5장 `route_violation` |
| `frame_acquired_at`의 의미와 시계 오차 (C-Q7) | 4.1 v1.5 시각 기준, `camera_config.latency_ms` |
| 임계값 유효성 검증 (C-Q8) | 4.1 v1.5 임계값 검증, 12장 v1.5 장애 주입 |
| AI 판정과 최종 판정 (C-Q9) | 4.1 v1.5 최종 판정 관계, 12장 v1.5 장애 주입 |
| 재시도 단계와 산출물 연결 (C-Q10) | 4.1 v1.5 attempt\_no·retry\_count, 상태 전이 이력 |
| 원천별 cutoff 컬럼 (C-Q11) | 4.3 v1.5 원천별 cutoff 비교 컬럼 표 |
| 표본 부족·결측 편향 (C-Q12) | 4.3 v1.5 결측 편향 |
| 데이터셋 B 평가의 해석 범위 (C-Q13) | 4.3 v1.5 결과 화면 고지 |
| SHAP 수치 기준 (C-Q14) | 4.3 v1.5 묶음 단위 SHAP 판정, 12장 패턴 검출 행 |
| 프로세스 중복 실행 (C-Q15) | 3장 v1.5 중복 실행 방지 |
| 백업 복구 가능성 (C-Q16) | 3장 v1.5 백업 완결성, 12장 v1.5 장애 주입 |
| 2시간 필수와 8시간 권장 (C-Q17) | 12장 v1.5 합격 조건 |
| `image_status` 업데이트와 권한 회수 충돌 (G-Q1) | 4.1 v1.5 이미지 무결성 상태, 5장 `image_check` |
| 재기동 순서와 READY 판정 (G-Q3) | 3장 v1.5 기동 완료(READY) 판정 |
| 시뮬레이터 재기동 시 IN\_PROGRESS (G-Q4) | 3장 v1.5 생산 시뮬레이터 재기동, 12장 v1.5 장애 주입 |
| Snapshot 대상 제품 범위 (G-Q5) | 4.3 v1.5 Snapshot 대상, `cutoff_ts` NOT NULL |
| `model_registry` 불변과 평가 기록 (G-Q6) | 4.3 v1.5 모델 평가 기록, 5장 `model_evaluation` |
| 12장 표의 `\|SHAP\|` 깨짐 (G-Q7) | 12장 패턴 검출 행을 abs(SHAP)로 고치고, v1.3부터 잘려 있던 합격 기준 열을 복원 |
| 승인 주체·기준 확정 (C-Q18) | 12장 v1.5 승인 주체와 기준 변경 규칙, 11·12장 확정 표기 |

## 18. 파일럿 검수 결과 반영 내역 (v1.6)

v1.5 기준으로 실시한 파일럿 검수(`docs/검수_결과표.md`)에서 나온 설계 변경을 반영했다. 스키마 변경은 없다. 결과표 6절의 D1~D10에 LLM 사람 검토에서 나온 두 항목을 더했다.

| # | 위치 | 변경 전 | 변경 후 | 근거 |
| --- | --- | --- | --- | --- |
| D1 | 11.1 메모리 절감 | Mixed Precision(AMP) | fp32 + grad clip 0.1 | GTX 16 계열 fp16 NaN, fp32 최대 VRAM 2.7GB (Phase 0 결과서) |
| D2 | 3장 LLM CPU 전용, 11.3 | `CUDA_VISIBLE_DEVICES`를 비움, `num_thread` 제한 | Windows `CUDA_VISIBLE_DEVICES=-1`, `OLLAMA_VULKAN=0`, 요청 `num_thread=1` | 2 이상이면 P2 p95 +33% 이상, 1이면 +10.1% (Phase 0 결과서) |
| D3 | 11.2 상주 VRAM | 측정 정의 없음 | torch `max_memory_reserved` | Phase 0 결과서 |
| D4 | 4.1-6 흐림 기준 | 단일 값 15 | camera\_config별 보정값, 정상 이미지 분포로 보정 (NEU-DET 2.0) | 처리 능력 측정에서 정상 이미지 30% 거부. **측정 후 낮춘 기준**이므로 결과표 제한 사항 L4 |
| D5 | 4.3-3 분할 조정 | "생성 파라미터를 조정한다" | 결정적 재생성(seed×1000+k, 최대 10회), `dataset.params.split_adjust` 기록 | 분석 검수 seed 2 |
| D6 | 12장 Alert 태깅 | 특정 시점 고정 | asof 전에 끝난 Alert만 비교 | Alert 검증 range 오류 |
| D7 | 11.4, 12장 8시간 운영 | 프로세스별 메모리 | Windows에서는 private bytes | 2시간 운영에서 working set이 -5~-62%로 감소 |
| D8 | 4.1 이미지 무결성, 3장 백업 | 전체 inspection | 합성 이력(`synthetic://`)을 파일 점검·복구 이미지 비교에서 제외. 백업은 DB 덤프 먼저, 파일 나중 | 운영 중 합성 이력 49,579건 MISSING 오표시, 1차 복구 시험 실패 |
| D9 | 3장 감독자 | HTTP health 실패 시 재시작 | heartbeat와 같은 유예(60초 연속 실패) | 2시간 운영 1차에서 UI 오재시작 |
| D10 | 1장, 12장 비전 | 실물 더미 샘플 | 실물 샘플 전에는 NEU-DET 대체(CC BY 4.0), 지표 표기 구분 | 결과표 L1, 라이선스 대장 |
| D11 | 4.3-6 LLM 리포트 | 형식·숫자·참조·인과 표현만 검증 | NG/OK 비교는 서버 렌더 `{feature.X.direction}`만, 방향 단어 거부, 한 문장 한 Feature, 차이 없는 Feature로 가설 금지 (`report-v2`) | 1차 사람 검토 20건 전부 부적합 (`docs/acceptance/llm_reports_for_review.md`) |
| D12 | 12장 LLM 사람 검토 | "리포트 20건" | 서로 다른 입력 20개의 출력(원본 hash 확인), NG·OK 통계와 대조, 입력에 없는 인과는 가능성 표현이라도 부적합 | 1차 20건이 temperature 0 때문에 서로 다른 출력 5건뿐이었음 |

**LLM 사람 검토 결과:** report-v1 1차 검토는 20건 모두 부적합, D11 적용 후 report-v2 2차 검토는 서로 다른 입력 20건 모두 적합(2026-12-11). 다음 버전 후보: 비교 문구가 든 문장의 유형 검증([예측] 오표기), 비교 문구 렌더 문법("높음는").

**바꾸지 않은 것:** 11·12장의 합격 수치는 그대로 두었다. 비전 class별 AP50(crazing 0.325, rolled-in\_scale 0.473 < 0.60)은 불합격으로 남기고, 처리 방향은 담당자가 결정한다(결과표 L2).

**다음 버전 후보:** 학습 데이터 조회(`features.load_frame`)가 데이터셋이 늘수록 느려진다. B 데이터셋 6개에서 20개로 늘리는 동안 전체 분석 시간이 494초에서 905초 이상으로 늘었다. 배치 분석 30분 기준은 아직 만족하지만, 운영 데이터가 쌓이면 다시 측정해야 한다. LLM 재시도 요청에 오류 코드만 주고 문제 문장을 알려 주지 않아서, temperature 0에서는 같은 위반이 반복되고 템플릿으로 대체된다(2차 입력 B\_s12).
