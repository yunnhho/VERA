# 비전 AI + 환경 판정 파일럿 시스템 설계서

Dec 8, 2026 · @yunnhho

## 1. 개요 및 결정 사항

카메라로 촬영한 제품의 **결함 종류·위치를 판정하는 비전 AI**와, **환경·공정·설비·자재 데이터를 판정·분석하는 AI**를 결합한 사내 파일럿이다. 샘플 데이터로 시연하며, 상업 사용이 가능한 라이선스의 오픈소스만 사용한다.

| 항목 | 결정 |
| --- | --- |
| 목표 수준 | 샘플(더미) 데이터 기반 사내 파일럿 (시연용) |
| 비전 출력 | 결함 종류 + 위치 (Object Detection, RT-DETR 유지) |
| 이미지 입력 | 실시간 카메라. 생산 시뮬레이터의 "검사 위치 도착" 이벤트로 자동 캡처 (v1.1: 주기 캡처에서 이벤트 트리거로 변경) |
| 제품 식별 | 생산 시뮬레이터가 product\_id, Lot, 교대조, 공정 경로를 발급 (v1.1) |
| 환경 데이터 수집 | IoT 센서 (MQTT). 파일럿은 센서 시뮬레이터로 대체 |
| 데이터 범위 | 환경(온도·습도 등), 공정 파라미터, 자재·Lot·공급업체, 설비 상태, 생산 컨텍스트 |
| 백엔드 | Python (FastAPI). 언어는 하나로 통일하고 프로세스는 역할별로 분리 (v1.1) |
| 분석 | 룰/SPC + CatBoost + Isolation Forest + SHAP 포함. SHAP 결과는 "예측 기여 요인 / 원인 후보"로 표현 (v1.1) |
| LLM | Ollama 로컬. 리포트를 만들 때만 로드 |
| UI | Streamlit |
| 실행 환경 | 사내 Windows PC: GeForce GTX 1650 Ti (VRAM 4GB), RAM 16GB. 확장 단계 사양은 미정이므로 장비에 따라 달라지는 값은 설정 파일로 분리 |
| 학습 데이터 | 실제 결함 데이터 없음. 더미 결함 데이터셋으로 먼저 진행 |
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
[생산 시뮬레이터] --MQTT: 제품 생성 / 공정 이동 / 검사 도착 이벤트--> Mosquitto
[센서 시뮬레이터 A/B] --MQTT: 환경·공정·설비 측정값----------> Mosquitto
                                    |
      +-----------------------------+------------------------------+
      v                             v                              v
 P1 Ingestor                 P2 Vision Worker                P3 Batch Worker
 MQTT 구독 → DB 적재          검사 도착 이벤트 → 카메라 캡처      APScheduler: Feature 생성
 룰/SPC 판정, Alert           → RT-DETR 추론 → OK/NG/REVIEW     → CatBoost / IF / SHAP
                                                              → Ollama 리포트
      |                             |                              |
      +--------------> PostgreSQL <-+---------> Local FS (이미지)
                           ^
        P4 FastAPI (조회·설정 API)      P5 Streamlit (화면)
```

**Windows PC 배포**

- **프로세스 분리 (v1.1):** P1\~P5를 각각 별도 프로세스로 실행한다. 하나가 멈춰도 나머지는 계속 동작한다. 파일럿은 단일 실행 스크립트로 띄우고, 확장 시 Windows 서비스(NSSM 등)로 등록한다.
- **설치:** PostgreSQL, Mosquitto, Ollama, Python을 네이티브로 설치하고 Docker는 쓰지 않는다.
- **GPU 사용 원칙 (VRAM 4GB, v1.1):** GPU에 상주하는 것은 P2의 RT-DETR 추론뿐이다. LLM은 리포트를 만들 때만 로드하고 바로 해제(Ollama keep\_alive=0)하거나 CPU로 실행한다. 학습은 시연 시간과 겹치지 않게 단독으로 실행한다.
- **장비 독립성 (v1.1):** device(cuda/cpu), 모델 크기, 배치 크기, 입력 해상도를 설정 파일로 분리한다. 확장 단계에서 사양이 바뀌어도 코드를 고치지 않고 대응할 수 있다.

## 4. 데이터 플로우

### 4.1 실시간 경로 (제품 1개 기준)

1. 생산 시뮬레이터가 제품을 생성하면서 `product_id`, Lot, 교대조, 공정 경로를 발급하고 `product`와 `product_process`에 기록한다.
2. 제품이 검사 위치에 도착하면 `inspect_arrived` 이벤트를 발행한다. Vision Worker가 이 이벤트를 받아 캡처한다. 이벤트 하나에 한 번만 캡처하므로 중복 촬영과 누락이 없다.
3. 이미지를 FS에 저장한 뒤 RT-DETR이 결함 목록(class, bbox, score)을 추론한다. `captured_at`, `inferred_at`, `status`(성공/실패/지연)를 따로 저장한다.
4. 결함 class별 임계값으로 OK/NG를 판정한다. 임계값은 설정 테이블에서 변경 이력과 함께 관리한다. 임계값 근처의 score는 `REVIEW`(재검 대상)로 분류한다.
5. 재검사 결과는 기존 결과를 덮어쓰지 않고 새 행으로 저장하며, `is_final`로 대표 결과를 지정한다.

### 4.2 센서 경로 (상시)

- 시뮬레이터가 publish하면 Ingestor가 subscribe해서 시계열 테이블에 적재한다.
- Topic 규칙: `factory/{line}/{equipment}/{category}`. category는 `env`, `process`, `equipment`, `product`(제품 이벤트) 중 하나다.
- Payload 예시: `{"msg_id": "...", "ts": "...(UTC)", "metrics": {...}}`. QoS 1을 쓰고 `msg_id` unique 제약으로 중복 적재를 막는다. 발생 시각 `event_ts`와 수신 시각 `received_ts`를 구분해 저장한다.
- **룰/SPC:** 규격 한계(Spec)와 관리 한계(Control)를 분리한다. 관리 한계는 데이터셋 A로 산출한다. 환경 이상은 제품 NG로 판정하지 않고 Alert로만 기록하며, Alert 구간에 해당 설비를 지난 제품에 태그를 붙인다.

### 4.3 분석 경로 (배치)

1. **Feature 생성:** 제품별로 `product_process`의 설비별 투입\~배출 구간(in\_ts\~out\_ts)에 해당하는 센서 통계(평균, 최대, 편차)를 구한다. 여기에 공정 파라미터 편차와 범위 이탈 여부, Lot/공급업체, 정비 후 경과 시간, 교대조를 더한다. 검사 시각 이후의 데이터는 쓰지 않아 미래 정보가 섞이지 않게 한다. 배치와 실시간은 같은 Feature 함수를 쓴다.
2. **CatBoost:** 학습 대상은 NG 여부(이진 분류)로 한정한다. 결함 class 예측은 범위 밖이다. 학습/검증 데이터는 기간 기준으로 나눈다.
3. **Isolation Forest:** 데이터셋 A(평상시)로 학습한다. 임계값은 A에서 나온 이상 점수의 상위 백분위로 정한다.
4. **SHAP:** 예측 기여 요인 Top N을 산출한다. 인과관계가 아니라 **원인 후보**로 표기한다.
5. **Ollama:** Feature 사전, 규격 한계, SHAP 값을 고정 템플릿으로 주입한다. 입력에 없는 숫자는 출력하지 못하게 하고, "원인 후보"라는 표현을 강제한다. 참조할 매뉴얼 문서가 생기면 RAG로 확장한다.
6. **실행 관리:** 모든 배치 실행은 `job_run`에 상태, 시작·종료 시각, 오류를 기록한다. 같은 작업은 한 번에 하나만 실행한다.

## 5. DB 스키마 (핵심 테이블)

| 구분 | 테이블 | 주요 컬럼 |
| --- | --- | --- |
| 마스터 | `equipment`, `material_lot`, `supplier` | 데이터셋끼리 공유 (dataset\_id 없음) |
| 생산 컨텍스트 | `product` | product\_id, dataset\_id, lot\_id, line, shift, created\_at |
| 공정 이력 (신규) | `product_process` | product\_id, equipment\_id, step, in\_ts, out\_ts |
| 비전 | `inspection` | inspection\_id, product\_id, captured\_at, inferred\_at, status, result(OK/NG/REVIEW), is\_final, image\_path, model\_version, camera\_config\_id |
| 비전 | `defect` | inspection\_id, class, bbox, score |
| 설정 (신규) | `threshold_config`, `camera_config` | 설정값, 적용 시작 시각, 변경 사유 |
| 시계열 | `sensor_reading` | msg\_id, dataset\_id, event\_ts, received\_ts, equipment\_id, metric, value |
| 시계열 | `process_param` | msg\_id, dataset\_id, event\_ts, equipment\_id, param, set\_value, actual\_value |
| 설비 | `maintenance_log` | equipment\_id, ts, type |
| 판정 (신규) | `alert` | dataset\_id, equipment\_id, start\_ts, end\_ts, rule, metric |
| 분석 | `feature_snapshot`, `prediction`, `report` | product\_id, features(JSONB), shap\_top, model\_version |
| 관리 (신규) | `dataset`, `job_run` | 생성 seed·파라미터·생성기 버전 / 작업 상태·실행 이력 |

- 마스터 테이블은 데이터셋끼리 공유하고, `dataset_id`는 사실(fact) 테이블에만 둔다. 각 데이터셋의 재현 정보는 `dataset` 테이블로 관리한다. (v1.1)
- 파티셔닝은 하지 않는다. `(dataset_id, equipment_id, event_ts)` 복합 인덱스만 둔다. (v1.1)
- 이미지는 파일을 먼저 저장한 뒤 DB에 적재한다. DB에 경로만 있고 파일이 없는 고아 레코드를 찾는 점검 Job을 둔다.

## 6. 기술 스택 및 라이선스

| 역할 | 선택 | 라이선스 |
| --- | --- | --- |
| API | FastAPI | MIT |
| 카메라 | OpenCV | Apache 2.0 |
| 결함 검출 | RT-DETR R18 (공식 구현 또는 HF Transformers 구현) | 코드는 Apache 2.0. 사전학습 가중치 라이선스는 별도 확인 |
| 딥러닝 | PyTorch | BSD |
| 라벨링 | Label Studio Community 또는 CVAT | Apache 2.0 / MIT |
| MQTT | Mosquitto, paho-mqtt | EPL-2.0 / EDL-1.0 |
| DB | PostgreSQL | PostgreSQL License |
| ML | CatBoost, scikit-learn, SHAP | Apache 2.0 / BSD / MIT |
| 스케줄러 | APScheduler | MIT |
| LLM | Ollama + Qwen3 4B 이하 (4-bit 양자화) | MIT / Apache 2.0. 실제로 쓸 모델 버전의 가중치 라이선스 확인 |
| UI | Streamlit | Apache 2.0 |
| 의존성 점검 | pip-licenses | 하위 의존성까지 라이선스 목록 산출 |

**제외한 것**

- **Ultralytics YOLO (v5, v8, 11, 26):** AGPL-3.0이다. 사내 도구에 쓰려면 유료 Enterprise License가 필요하고, 우리 데이터로 학습한 가중치에도 AGPL이 적용된다.
- **YOLOv7, YOLOv9:** GPL-3.0이라 제외한다.
- **YOLO-NAS:** 사전학습 가중치에 상업 사용 제한이 있고 유지보수가 중단됐다.
- **YOLOX:** Apache 2.0으로, 상업 사용이 가능한 유일한 YOLO 계열이다. RT-DETR 학습이 4GB VRAM에서 어려우면 대체 후보로 쓴다.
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

**시연 B의 의미 (v1.1):** 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾아내는지 확인하는 **기능 검증**이다. 실제 공정의 불량 원인을 분석하는 성능을 뜻하지 않는다. 이 점을 화면과 리포트에 명시한다.

## 8. 구축 단계

1. **데이터 기반:** PostgreSQL과 Mosquitto를 설치하고, 공정 이력·설정·관리 테이블을 포함한 스키마를 만든다. 생산·센서 시뮬레이터(A/B)와 Ingestor를 만든다.
2. **비전 데이터:** 더미 결함 데이터셋을 확보하고 출처와 라이선스를 확인한다. 라벨링한 뒤 학습/검증 데이터를 촬영 세션 단위로 나눈다.
3. **비전 모델:** RT-DETR-R18을 fine-tuning한다. 4GB VRAM에 맞춰 배치 크기와 해상도를 조정한다. Vision Worker에 연결하고 Recall(우선), Precision, mAP를 측정한다.
4. **판정·분석:** 룰/SPC를 붙이고 Feature Job, CatBoost, Isolation Forest, SHAP, `job_run` 기록을 만든다.
5. **LLM·UI:** Ollama 템플릿 리포트, Streamlit 4개 화면, A/B 시연 시나리오를 만든다.

## 9. 미결정 사항 및 리스크

### 미결정 사항

1. **더미 결함 데이터셋:** 출처와 라이선스를 정해야 한다. 대표적인 공개 데이터셋 MVTec AD는 비상업용이라 쓸 수 없다.
2. **시연 제품과 결함 class:** 대상 제품, 결함 종류, 목표 이미지 수를 정해야 한다.
3. **카메라 종류:** USB 웹캠으로 할지 산업용 카메라로 할지 정해야 한다.
4. **시나리오 B 주입 조건:** 어떤 요인을 얼마나 강하게 주입할지 정해야 한다.
5. **확장 단계 하드웨어:** 사양이 미정이다.

### 리스크

- **VRAM 4GB (GTX 1650 Ti):** RT-DETR 학습 시 배치 크기와 해상도를 크게 낮춰야 하고 학습 시간이 길어질 수 있다. 실측해서 학습이 안 되면 YOLOX나 경량 DETR 계열(D-FINE-S 등)로 전환한다. LLM은 GPU에 상주시키지 않는다.
- **RAM 16GB:** 프로세스 5개, PostgreSQL, LLM(CPU 실행)을 함께 돌리면 여유가 적다. LLM은 4B 이하 4-bit 모델로 제한한다.
- **더미 데이터의 한계:** 더미 데이터로 얻은 비전 성능은 실제 제품에서의 성능을 보장하지 않는다.
- **합성 데이터 오해:** 시연 B 결과를 실제 원인 분석 성능으로 오해할 위험이 있다. 화면과 리포트의 표기로 통제한다.
- **실제 라인 확장:** MES/PLC에서 제품 ID와 공정 이력을 받아오는 연동이 선행되어야 한다.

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

**파일럿 범위 밖으로 둔 항목:** MQTT 브로커 영속화와 메시지 복구, 백업·복구 정책, 센서 교정 이력, 외부 고객에게 배포할 때의 라이선스 조건(C-H02), 실제 라인의 MES/PLC 연동.
