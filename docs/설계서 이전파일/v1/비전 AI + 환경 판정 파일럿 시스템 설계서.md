# 비전 AI + 환경 판정 파일럿 시스템 설계서

Dec 8, 2026 · @yunnhho

## 1. 개요 및 결정 사항

카메라로 촬영한 제품의 **결함 종류·위치를 판정하는 비전 AI**와, **환경·공정·설비·자재 데이터를 판정·분석하는 AI**를 결합한 사내 파일럿이다. 샘플 데이터로 시연하며, 상업 사용이 가능한 라이선스의 오픈소스만 사용한다.

| 항목 | 결정 |
| --- | --- |
| 목표 수준 | 샘플 데이터 기반 사내 파일럿 (시연용) |
| 비전 출력 | 결함 종류 + 위치 (Object Detection) |
| 이미지 입력 | 실시간 카메라, 주기 트리거 자동 캡처 |
| 환경 데이터 수집 | IoT 센서 (MQTT). 파일럿은 센서 시뮬레이터로 대체 |
| 데이터 범위 | 환경(온도·습도 등), 공정 파라미터, 자재·Lot·공급업체, 설비 상태, 생산 컨텍스트 |
| 백엔드 | Python 단일 (FastAPI) |
| LLM | 포함 (Ollama 로컬) |
| UI | Streamlit |
| 실행 환경 | 사내 Windows PC (학습·추론·운영 모두) |
| 학습 데이터 | 현재 결함 데이터 없음. 신규 수집·라벨링 필요 |
| 시연 데이터셋 | 2종(정상 분포 / 인과관계 주입) 모두 생성·시연 |

## 2. 유사 시스템 조사 요약

- **환경 센서:** 온도·습도 외에 소음·진동·분진까지 수집해 검사 수준을 조절하는 사례가 있다. ([USPTO 11216935](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11216935))
- **불량 원인:** 최종 검사에서 걸린 불량은 앞 공정의 온도 변동, 설비 설정 오류, 원자재 편차에서 비롯되는 경우가 많다. ([Manufacturing Today](https://manufacturing-today.com/tech-brief/predictive-quality-early-defect-detection/))
- **공정 파라미터:** 실측값뿐 아니라 목표값 대비 편차와 범위 이탈 여부를 별도 feature로 쓴다. ([Oracle Adaptive Intelligent Apps](https://docs.oracle.com/cloud/latest/adaptive-intelligent-apps-mfg/AIMUG/T667475T667485.htm))
- **비전 데이터 관리:** 이미지와 함께 제품 식별정보, 생산 시점, 공정 단계, 검사 결과를 묶어 관리해야 한다. ([Alchera](https://www.alchera.ai/resource/blog/data-smart-factory-quality-inspection-vision-ai-data-pipeline-implementation))

**설계 원칙:** 모든 데이터를 `product_id`와 `timestamp`로 연결한다.

## 3. 전체 아키텍처

```
[카메라] --OpenCV--> Capture Worker (주기 자동 캡처)
[센서 시뮬레이터 A/B] --MQTT--> Mosquitto
                 |
                 v
FastAPI (Python 단일)
 ① Vision Service : RT-DETR 추론 → 결함 class/bbox/score
 ② MQTT Ingestor  : 환경·공정·설비 데이터 적재
 ③ Judge Service  : 룰/SPC 실시간 판정
 ④ Analysis Jobs  : Feature 생성 → CatBoost / Isolation Forest / SHAP (APScheduler 배치)
 ⑤ Report Service : Ollama LLM 리포트
        |                        |
        v                        v
   PostgreSQL              Local FS (이미지)
        ^
        |
   Streamlit (실시간 검사 / 센서 추이 / 불량 분석 / 리포트)
```

**Windows PC 배포**

- **네이티브 설치 권장:** PostgreSQL, Mosquitto, Ollama는 모두 Windows 설치본이 있다. Python(FastAPI, PyTorch)도 네이티브로 설치한다.
- **GPU:** NVIDIA GPU가 있으면 PyTorch CUDA 빌드를 쓰고, 없으면 CPU로 동작한다. (9장 미결정 사항 참고)
- **Docker는 선택:** Docker Desktop은 일정 규모 이상 기업이 상업적으로 쓰면 유료 구독이 필요하다. 쓰려면 WSL2에 Docker Engine을 직접 설치하거나 네이티브 설치로 대체한다.

## 4. 데이터 플로우

### 4.1 실시간 경로 (제품 1개 기준)

1. 주기 트리거(N초)가 걸리면 카메라가 캡처하고 `product_id`를 발급한다. 이미지는 Local FS에 저장한다.
2. RT-DETR이 결함 목록(class, bbox, score)을 추론한다.
3. 결함 class별 임계값 룰로 OK/NG를 판정하고 `inspection`과 `defect`에 저장한다.
4. 같은 시점의 센서값이 룰/SPC 기준을 벗어나면 환경 이상 alert를 생성한다.

### 4.2 센서 경로 (상시)

- 시뮬레이터가 publish하면 Ingestor가 subscribe해서 시계열 테이블에 적재한다.
- Topic 규칙: `factory/{line}/{equipment}/{category}`. category는 `env`, `process`, `equipment` 중 하나다.
- Payload 예시: `{"ts": "...", "metrics": {"temp": 24.1, "humidity": 45.2}}`

### 4.3 분석 경로 (배치)

1. **Feature 생성:** 검사 직전 N분의 센서 통계(평균, 최대, 편차), 공정 파라미터 편차와 범위 이탈 여부, Lot/공급업체, 정비 후 경과 시간, 교대조를 모아 `product_id` 단위 행을 만든다.
2. **CatBoost:** NG 여부와 결함 class를 예측한다. 범주형 데이터(업체, Lot, 교대)에 강하다.
3. **Isolation Forest:** 라벨 없이 이상 환경을 탐지한다.
4. **SHAP:** 불량 기여 요인 Top N을 산출한다.
5. **Ollama:** 집계 결과와 SHAP 요인으로 일일 리포트와 원인 가설을 생성한다. 수치 계산은 하지 않고 해석만 맡는다.

## 5. DB 스키마 (핵심 테이블)

| 구분 | 테이블 | 주요 컬럼 |
| --- | --- | --- |
| 마스터 | `equipment`, `material_lot`, `supplier` | lot\_id, supplier\_id, grade |
| 생산 컨텍스트 | `product` | product\_id, lot\_id, line, step, shift, created\_at |
| 비전 | `inspection` | product\_id, ts, result, image\_path, model\_version |
| 비전 | `defect` | inspection\_id, class, bbox, score |
| 시계열 | `sensor_reading` | ts, equipment\_id, metric, value (long format) |
| 시계열 | `process_param` | ts, equipment\_id, param, set\_value, actual\_value |
| 설비 | `maintenance_log` | equipment\_id, ts, type |
| 분석 | `feature_snapshot`, `prediction`, `report` | product\_id, features(JSONB), shap\_top |

- 모든 테이블에 `dataset_id`를 둔다. 실시간 데이터와 시연 데이터셋 A/B를 구분하기 위해서다.
- `sensor_reading`과 `process_param`은 시간 기준으로 파티셔닝한다.

## 6. 기술 스택 및 라이선스

| 역할 | 선택 | 라이선스 |
| --- | --- | --- |
| API | FastAPI | MIT |
| 카메라 | OpenCV | Apache 2.0 |
| 결함 검출 | RT-DETR (HF Transformers 구현) | Apache 2.0 |
| 딥러닝 | PyTorch | BSD |
| 라벨링 | Label Studio Community 또는 CVAT | Apache 2.0 / MIT |
| MQTT | Mosquitto, paho-mqtt | EPL-2.0 / EDL-1.0 |
| DB | PostgreSQL | PostgreSQL License |
| ML | CatBoost, scikit-learn, SHAP | Apache 2.0 / BSD / MIT |
| 스케줄러 | APScheduler | MIT |
| LLM | Ollama + Qwen3 | MIT / Apache 2.0 |
| UI | Streamlit | Apache 2.0 |

**제외한 것**

- **Ultralytics YOLO, Ultralytics 경유 RT-DETR:** AGPL-3.0이라 제외한다.
- **MinIO:** AGPL-3.0이라 이미지 저장소로 쓰지 않고 Local FS를 쓴다.
- **TimescaleDB:** 주요 기능이 Timescale License(TSL)라서 순수 PostgreSQL을 쓴다.
- **Docker Desktop:** 일정 규모 이상 기업의 상업 사용은 유료라서 쓰지 않는다. 필요하면 WSL2 + Docker Engine으로 대체한다.

## 7. 시연 데이터셋 2종

| 구분 | A. 정상 분포 (Baseline) | B. 인과관계 주입 (Scenario) |
| --- | --- | --- |
| 목적 | 이상 감지·SPC 시연, 평상시 기준선 | 원인 분석(CatBoost + SHAP)과 LLM 리포트 시연 |
| 센서·공정 값 | 정상 범위 안에서 노이즈와 일주기 변동 | 특정 조건을 주입 (예: 습도 상승, 정비 후 경과 시간 증가, 특정 공급업체 Lot) |
| 불량 | 낮은 기저 불량률, 요인과 무관 | 조건이 충족되면 불량률과 특정 결함 class 확률이 상승 |
| 기대 결과 | SHAP에서 뚜렷한 요인 없음 | SHAP Top 요인이 주입한 조건과 일치 |

**실시간 경로와 분석 경로는 분리한다.** 실시간 카메라 판정은 실제 사진 기반이라 시뮬레이터 센서값과 인과관계가 없다. 그래서 분석 시연은 센서값과 검사 결과를 함께 생성한 **합성 이력 데이터**로 하고, 카메라 시연은 실시간 판정 흐름을 보여주는 데 쓴다. 둘은 `dataset_id`로 구분한다.

## 8. 구축 단계

1. **데이터 파이프라인:** PostgreSQL과 Mosquitto를 설치하고, 센서 시뮬레이터(A/B), Ingestor, 카메라 자동 캡처, DB 적재를 만든다.
2. **비전 데이터 확보:** 샘플 제품을 선정하고 결함 class를 정의한 뒤, 정상·결함 이미지를 촬영하고 라벨링한다.
3. **비전 모델:** RT-DETR을 fine-tuning하고 추론 API를 붙인다.
4. **판정·분석:** 룰/SPC를 붙이고, 합성 이력 데이터를 생성한 뒤 Feature Job, CatBoost, Isolation Forest, SHAP을 붙인다.
5. **LLM·UI:** Ollama 리포트와 Streamlit 4개 화면을 만들고 A/B 시연 시나리오를 구성한다.

## 9. 미결정 사항 및 리스크

### 미결정 사항

1. **사내 PC 사양:** NVIDIA GPU가 있는지, VRAM이 얼마인지에 따라 RT-DETR 학습 가능 여부와 LLM 모델 크기가 정해진다.
2. **자동 캡처 주기:** 주기(N초)와, 제품이 없을 때 빈 화면을 캡처하지 않는 방법을 정해야 한다.
3. **시연 제품과 결함 class:** 대상 제품, 결함 종류, 목표 수집 이미지 수를 정해야 한다.
4. **카메라 종류:** USB 웹캠으로 할지 산업용 카메라로 할지 정해야 한다.
5. **시나리오 B 주입 조건:** 어떤 요인을 얼마나 강하게 주입할지 정해야 한다.

### 리스크

- **결함 데이터 0건:** Object Detection은 class별 라벨링 데이터가 필수라서 수집과 라벨링이 일정의 최대 병목이다.
  - 공개 데이터셋 MVTec AD는 CC BY-NC-SA 4.0이라 상업 사용이 불가하므로 사내 사용 전에 검토가 필요하다.
  - 대안 1: 의도적으로 결함 샘플을 제작한다.
  - 대안 2: 정상 이미지만으로 학습 가능한 Anomalib(Apache 2.0)로 먼저 OK/NG를 시연하고, 이후 RT-DETR로 확장한다.
- **GPU 부재:** GPU가 없으면 RT-DETR 학습이 사실상 불가능할 정도로 느리고, LLM 응답도 지연된다.
- **데이터 비연계:** 실시간 경로와 분석 경로가 분리되어 있어서 시연할 때 이 점을 명확히 설명해야 한다. (7장 참고)
