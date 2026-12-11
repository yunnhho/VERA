# LLM 리포트 사람 검토 (설계서 12장 v1.4, report-v2)

각 리포트를 평가 기준표로 확인한다: ① 데이터와 일치 ② 인과 단정 없음 ③ 근거 참조 존재. 부적합 0건이 합격.

| report_id | 데이터셋 | 템플릿 대체 | 원본 md5 | ① 일치 | ② 단정 없음 | ③ 근거 | 판정 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 21 | B_s6 | 아니오 | 58f92b4d | 적합 | 적합 | 적합 | PASS |
| 22 | B_s7 | 아니오 | 9b5faf16 | 적합 | 적합 | 적합 | PASS |
| 23 | B_s8 | 아니오 | 9eb6de63 | 적합 | 적합 | 적합 | PASS |
| 24 | B_s9 | 아니오 | 3de0da20 | 적합 | 적합 | 적합 | PASS (비고) |
| 25 | B_s10 | 아니오 | 05204b8d | 적합 | 적합 | 적합 | PASS |
| 26 | B_s11 | 아니오 | ca280b13 | 적합 | 적합 | 적합 | PASS |
| 28 | B_s13 | 아니오 | 616228b2 | 적합 | 적합 | 적합 | PASS |
| 29 | B_s14 | 아니오 | 8febe94d | 적합 | 적합 | 적합 | PASS |
| 30 | B_s15 | 아니오 | 006719f6 | 적합 | 적합 | 적합 | PASS |
| 31 | B_s16 | 아니오 | 8dd0441e | 적합 | 적합 | 적합 | PASS |
| 32 | B_s17 | 아니오 | a4b644b9 | 적합 | 적합 | 적합 | PASS |
| 33 | B_s18 | 아니오 | 1e83b3ba | 적합 | 적합 | 적합 | PASS |
| 34 | B_s19 | 아니오 | cdd52e20 | 적합 | 적합 | 적합 | PASS |
| 35 | B_s20 | 아니오 | 0ec698c7 | 적합 | 적합 | 적합 | PASS |
| 36 | B_s1 | 아니오 | 3385a0fa | 적합 | 적합 | 적합 | PASS |
| 37 | B_s2_adj | 아니오 | e52eeffd | 적합 | 적합 | 적합 | PASS |
| 38 | B_s3 | 아니오 | ba9ea7d6 | 적합 | 적합 | 적합 | PASS (비고) |
| 39 | B_s4 | 아니오 | 9a7a093f | 적합 | 적합 | 적합 | PASS |
| 40 | B_s5 | 아니오 | 039894aa | 적합 | 적합 | 적합 | PASS |
| 41 | B_s21 | 아니오 | 8498f9fb | 적합 | 적합 | 적합 | PASS |

## 2차 검토 결과 (2026-12-11, 검토자 @yunnhho) — 합격 (20건 PASS, 부적합 0)

- 입력이 서로 다른 데이터셋 20개(B_s1~B_s21, B_s2_adj, B_s12 제외)에서 나온 출력이고, 원본 응답 md5 20개가 모두 다르다. 템플릿 대체 0, 원본 응답 보존 20/20 (`var/acceptance/llm/summary_report-v2.json`).
- NG/OK 비교 문구는 서버가 test 데이터로 렌더하므로 방향·수치는 데이터와 일치한다. LLM이 쓴 부분(Feature 선택, 문장 유형, 연결 문장)을 검토했다. 차이 없는 Feature는 모두 [관측]으로만 쓰였고, Feature 간 관계·인과 주장은 없다.
- 비고 (PASS, 다음 버전 후보): report 24(B_s9) 문장 2는 관측 내용에 [예측] 유형을 오표기했다. report 38(B_s3) 문장 4·5는 "…보다 높음는"으로 문법이 깨졌다. report 41(B_s21)은 가설 없이 관측만 썼다(충족률 Feature 경고 자동 표시).
- 제외: report 27(B_s12)은 검증기가 차이 없는 Feature의 가설을 거부했고 재시도도 같은 출력이라 템플릿으로 대체되었다(대체 경로 정상 동작). 12장 기준이 "검증을 통과한 리포트 20건"이라 B_s21로 대체했다.
- 재시도 후 통과 2건: B_s2_adj(hypothesis_no_difference), B_s4(direction_word).
- 기록: DB `report_review` round 2 (report 21~26, 28~41). 1차 검토(report-v1, 전부 FAIL)는 `llm_reports_for_review.md`.

## report 21 (B_s6)

# 분석 리포트

- 데이터셋: B_s6 (B)
- 분석 기간: 2026-01-30 03:57 ~ 2026-02-03 07:49 UTC
- 모델: cb-B_s6-fv1-7145a8e656 (feature_version fv1)
- 실행 시각: 2026-12-11 02:29:09 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.178 | 0.723 | 0.177 | 0.458 | 99 | 460 | 38 | 612 | 0.113 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | ovn02_alert_s | 0.0806 |
| 2 | prs01_maint_h | 0.0616 |
| 3 | grade | 0.0528 |
| 4 | ovn02_humidity_mean | 0.0325 |
| 5 | ins01_maint_h | 0.0124 |

상관 묶음 (|r|>0.8 함께 보고):

- ovn02_alert_s (합 0.0806)
- prs01_maint_h (합 0.0616)
- grade (합 0.0528)
- ovn02_humidity_mean, ovn02_humidity_max, ovn02_alert_n (합 0.0325)
- ovn02_dust_mean, ctg01_humidity_mean, ovn02_temperature_max, ctg01_temperature_max, mix01_temperature_mean, mix01_humidity_mean (합 0.0185)

## 요약

- [관측] ovn02_alert_s: NG 쪽 평균(2608.075 초)이 OK 쪽 평균(2332.110 초)보다 높음. (근거: ovn02_alert_s 평균 |SHAP| 0.0806)
- [관측] prs01_maint_h: NG 쪽 평균(43.111 시간)이 OK 쪽 평균(38.230 시간)보다 높음. (근거: prs01_maint_h 평균 |SHAP| 0.0616)
- [관측] grade: NG·OK 최빈값이 같음(A). (근거: grade 평균 |SHAP| 0.0528)
- [가설] ovn02_humidity_mean의 비교 결과(NG 쪽 평균(55.947 %RH)이 OK 쪽 평균(52.079 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_mean 평균 |SHAP| 0.0325)
- [가설] ins01_maint_h의 비교 결과(NG 쪽 평균(37.177 시간)이 OK 쪽 평균(34.752 시간)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ins01_maint_h 평균 |SHAP| 0.0124)

## report 22 (B_s7)

# 분석 리포트

- 데이터셋: B_s7 (B)
- 분석 기간: 2026-01-30 10:57 ~ 2026-02-03 14:59 UTC
- 모델: cb-B_s7-fv1-f3c9a16988 (feature_version fv1)
- 실행 시각: 2026-12-11 02:42:25 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.273 | 0.836 | 0.186 | 0.446 | 127 | 554 | 25 | 469 | 0.129 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | prs01_maint_h | 0.1581 |
| 2 | ovn02_humidity_mean | 0.0625 |
| 3 | ovn02_humidity_max | 0.0518 |
| 4 | supplier_id | 0.0517 |
| 5 | ovn02_alert_s | 0.0508 |

상관 묶음 (|r|>0.8 함께 보고):

- ovn02_humidity_mean, ovn02_humidity_max, ovn02_alert_s, ovn02_alert_n (합 0.1651)
- prs01_maint_h (합 0.1581)
- ovn01_temperature_mean, ctg01_temperature_mean, mix01_temperature_max, mix01_humidity_max, ctg01_humidity_mean, ctg01_temperature_max (합 0.0677)
- supplier_id (합 0.0517)
- grade (합 0.0503)

## 요약

- [관측] prs01_maint_h: NG 쪽 평균(57.473 시간)이 OK 쪽 평균(51.667 시간)보다 높음. (근거: prs01_maint_h 평균 |SHAP| 0.1581)
- [관측] ovn02_humidity_mean: NG 쪽 평균(58.261 %RH)이 OK 쪽 평균(53.011 %RH)보다 높음. (근거: ovn02_humidity_mean 평균 |SHAP| 0.0625)
- [관측] ovn02_humidity_max: NG 쪽 평균(64.205 %RH)이 OK 쪽 평균(59.156 %RH)보다 높음. (근거: ovn02_humidity_max 평균 |SHAP| 0.0518)
- [관측] supplier_id: NG·OK 최빈값이 다름(NG SUP-C, OK SUP-A). (근거: supplier_id 평균 |SHAP| 0.0517)
- [가설] ovn02_alert_s의 비교 결과(NG 쪽 평균(2879.899 초)이 OK 쪽 평균(2321.448 초)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_alert_s 평균 |SHAP| 0.0508)

## report 23 (B_s8)

# 분석 리포트

- 데이터셋: B_s8 (B)
- 분석 기간: 2026-01-30 18:19 ~ 2026-02-03 06:52 UTC
- 모델: cb-B_s8-fv1-f74074a9db (feature_version fv1)
- 실행 시각: 2026-12-11 02:55:52 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.213 | 0.764 | 0.144 | 0.395 | 94 | 557 | 29 | 497 | 0.105 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | grade | 0.1445 |
| 2 | ovn02_humidity_mean | 0.1166 |
| 3 | prs01_maint_h | 0.0854 |
| 4 | ovn02_alert_s | 0.0552 |
| 5 | ovn02_humidity_max | 0.0483 |

상관 묶음 (|r|>0.8 함께 보고):

- ovn02_humidity_mean, ovn02_humidity_max (합 0.1649)
- grade (합 0.1445)
- prs01_maint_h (합 0.0854)
- ovn02_alert_s (합 0.0552)
- ins01_maint_h (합 0.0255)

## 요약

- [관측] grade: NG·OK 최빈값이 같음(A). (근거: grade 평균 |SHAP| 0.1445)
- [가설] ovn02_humidity_mean의 비교 결과(NG 쪽 평균(53.244 %RH)이 OK 쪽 평균(48.619 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_mean 평균 |SHAP| 0.1166)
- [관측] prs01_maint_h: NG 쪽 평균(30.851 시간)과 OK 쪽 평균(30.029 시간)이 비슷함. (근거: prs01_maint_h 평균 |SHAP| 0.0854)
- [관측] ovn02_alert_s: NG 쪽 평균(2487.014 초)과 OK 쪽 평균(2425.925 초)이 비슷함. (근거: ovn02_alert_s 평균 |SHAP| 0.0552)
- [가설] ovn02_humidity_max의 비교 결과(NG 쪽 평균(58.533 %RH)이 OK 쪽 평균(54.705 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_max 평균 |SHAP| 0.0483)

## report 24 (B_s9)

# 분석 리포트

- 데이터셋: B_s9 (B)
- 분석 기간: 2026-01-30 03:10 ~ 2026-02-03 04:19 UTC
- 모델: cb-B_s9-fv1-a05c09febe (feature_version fv1)
- 실행 시각: 2026-12-11 03:10:40 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.145 | 0.805 | 0.122 | 0.349 | 99 | 712 | 24 | 388 | 0.101 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | grade | 0.2244 |
| 2 | prs01_maint_h | 0.1072 |
| 3 | ovn02_humidity_mean | 0.0958 |
| 4 | ovn02_humidity_max | 0.0441 |
| 5 | mix01_humidity_mean | 0.0419 |

상관 묶음 (|r|>0.8 함께 보고):

- grade (합 0.2244)
- mix01_humidity_mean, ctg01_humidity_max, ctg01_temperature_max, ctg01_humidity_mean, mix01_temperature_max, mix01_humidity_max (합 0.2113)
- ovn02_humidity_mean, ovn02_humidity_max (합 0.1399)
- prs01_maint_h, mix01_maint_h (합 0.1141)
- ovn02_alert_s (합 0.0307)

## 요약

- [관측] grade: NG·OK 최빈값이 같음(A). (근거: grade 평균 |SHAP| 0.2244)
- [예측] prs01_maint_h: NG 쪽 평균(42.870 시간)이 OK 쪽 평균(39.571 시간)보다 높음. (근거: prs01_maint_h 평균 |SHAP| 0.1072)
- [가설] prs01_maint_h의 비교 결과(NG 쪽 평균(42.870 시간)이 OK 쪽 평균(39.571 시간)보다 높음)는 불량과 관련될 가능성이 있다. (근거: prs01_maint_h 평균 |SHAP| 0.1072)
- [관측] ovn02_humidity_mean: NG 쪽 평균(49.504 %RH)과 OK 쪽 평균(48.598 %RH)이 비슷함. (근거: ovn02_humidity_mean 평균 |SHAP| 0.0958)
- [관측] ovn02_humidity_max: NG 쪽 평균(55.454 %RH)과 OK 쪽 평균(54.779 %RH)이 비슷함. (근거: ovn02_humidity_max 평균 |SHAP| 0.0441)
- [관측] mix01_humidity_mean: NG 쪽 평균(42.093 %RH)과 OK 쪽 평균(42.722 %RH)이 비슷함. (근거: mix01_humidity_mean 평균 |SHAP| 0.0419)

## report 25 (B_s10)

# 분석 리포트

- 데이터셋: B_s10 (B)
- 분석 기간: 2026-01-30 09:28 ~ 2026-02-03 14:18 UTC
- 모델: cb-B_s10-fv1-b24bfaf044 (feature_version fv1)
- 실행 시각: 2026-12-11 03:25:35 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.327 | 0.875 | 0.150 | 0.440 | 112 | 634 | 16 | 463 | 0.104 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | prs01_maint_h | 0.1251 |
| 2 | grade | 0.1140 |
| 3 | ovn02_humidity_mean | 0.1061 |
| 4 | ins01_maint_h | 0.0469 |
| 5 | ovn02_alert_s | 0.0399 |

상관 묶음 (|r|>0.8 함께 보고):

- ovn02_humidity_mean, ovn02_alert_s, ovn02_humidity_max, ovn02_alert_n (합 0.1784)
- prs01_maint_h (합 0.1251)
- grade (합 0.1140)
- ins01_maint_h (합 0.0469)
- ovn02_temperature_mean, prs01_temperature_max, mix01_temperature_mean, prs01_temperature_mean, mix01_temperature_max, mix01_humidity_mean (합 0.0317)

## 요약

- [관측] prs01_maint_h: NG 쪽 평균(56.731 시간)이 OK 쪽 평균(52.485 시간)보다 높음. (근거: prs01_maint_h 평균 |SHAP| 0.1251)
- [가설] prs01_maint_h의 비교 결과(NG 쪽 평균(56.731 시간)이 OK 쪽 평균(52.485 시간)보다 높음)는 불량과 관련될 가능성이 있다. (근거: prs01_maint_h 평균 |SHAP| 0.1251)
- [관측] grade: NG·OK 최빈값이 같음(A). (근거: grade 평균 |SHAP| 0.1140)
- [가설] ovn02_humidity_mean의 비교 결과(NG 쪽 평균(60.213 %RH)이 OK 쪽 평균(52.300 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_mean 평균 |SHAP| 0.1061)
- [가설] ins01_maint_h의 비교 결과(NG 쪽 평균(41.552 시간)이 OK 쪽 평균(36.158 시간)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ins01_maint_h 평균 |SHAP| 0.0469)
- [가설] ovn02_alert_s의 비교 결과(NG 쪽 평균(2857.326 초)이 OK 쪽 평균(1939.500 초)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_alert_s 평균 |SHAP| 0.0399)

## report 26 (B_s11)

# 분석 리포트

- 데이터셋: B_s11 (B)
- 분석 기간: 2026-01-30 17:24 ~ 2026-02-03 03:20 UTC
- 모델: cb-B_s11-fv1-909f926bf0 (feature_version fv1)
- 실행 시각: 2026-12-11 03:40:03 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.308 | 0.839 | 0.150 | 0.437 | 104 | 591 | 20 | 463 | 0.105 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | grade | 0.1232 |
| 2 | ovn02_humidity_mean | 0.0801 |
| 3 | prs01_maint_h | 0.0434 |
| 4 | ovn02_humidity_max | 0.0394 |
| 5 | ovn01_maint_h | 0.0176 |

상관 묶음 (|r|>0.8 함께 보고):

- grade (합 0.1232)
- ovn02_humidity_mean, ovn02_humidity_max (합 0.1195)
- prs01_maint_h, ovn02_maint_h (합 0.0573)
- ovn02_dust_mean, ins01_temperature_mean, mix01_temperature_mean, prs01_temperature_max, mix01_temperature_max, ctg01_temperature_max (합 0.0524)
- ovn01_maint_h (합 0.0176)

## 요약

- [관측] grade: NG·OK 최빈값이 다름(NG C, OK A). (근거: grade 평균 |SHAP| 0.1232)
- [가설] ovn02_humidity_mean의 비교 결과(NG 쪽 평균(59.664 %RH)이 OK 쪽 평균(50.532 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_mean 평균 |SHAP| 0.0801)
- [가설] prs01_maint_h의 비교 결과(NG 쪽 평균(37.630 시간)이 OK 쪽 평균(33.042 시간)보다 높음)는 불량과 관련될 가능성이 있다. (근거: prs01_maint_h 평균 |SHAP| 0.0434)
- [가설] ovn02_humidity_max의 비교 결과(NG 쪽 평균(64.790 %RH)이 OK 쪽 평균(56.605 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_max 평균 |SHAP| 0.0394)
- [관측] ovn01_maint_h: NG 쪽 평균(48.598 시간)과 OK 쪽 평균(47.265 시간)이 비슷함. (근거: ovn01_maint_h 평균 |SHAP| 0.0176)

## report 28 (B_s13)

# 분석 리포트

- 데이터셋: B_s13 (B)
- 분석 기간: 2026-01-30 04:00 ~ 2026-02-03 10:39 UTC
- 모델: cb-B_s13-fv1-a9cd593f86 (feature_version fv1)
- 실행 시각: 2026-12-11 04:19:16 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.204 | 0.467 | 0.179 | 0.444 | 50 | 230 | 57 | 882 | 0.088 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | grade | 0.1699 |
| 2 | prs01_maint_h | 0.1127 |
| 3 | ovn02_humidity_mean | 0.0999 |
| 4 | ovn02_humidity_max | 0.0572 |
| 5 | ovn02_alert_s | 0.0565 |

상관 묶음 (|r|>0.8 함께 보고):

- grade (합 0.1699)
- ovn02_humidity_mean, ovn02_humidity_max, ovn02_alert_n (합 0.1680)
- prs01_maint_h (합 0.1127)
- prs01_temperature_mean, ovn02_dust_mean, ins01_humidity_max, prs01_humidity_mean, ins01_humidity_mean, mix01_temperature_mean (합 0.0854)
- ovn02_maint_h, ovn01_maint_h, ctg01_maint_h (합 0.0712)

## 요약

- [관측] grade의 비교 결과는 NG·OK 최빈값이 같음(A)입니다. (근거: grade 평균 |SHAP| 0.1699)
- [가설] prs01_maint_h의 비교 결과(NG 쪽 평균(32.146 시간)이 OK 쪽 평균(26.078 시간)보다 높음)는 불량과 관련될 가능성이 있습니다. (근거: prs01_maint_h 평균 |SHAP| 0.1127)
- [가설] ovn02_humidity_mean의 비교 결과(NG 쪽 평균(55.143 %RH)이 OK 쪽 평균(49.474 %RH)보다 높음)는 불량과 관련될 가능성이 있습니다. (근거: ovn02_humidity_mean 평균 |SHAP| 0.0999)
- [가설] ovn02_humidity_max의 비교 결과(NG 쪽 평균(60.701 %RH)이 OK 쪽 평균(55.378 %RH)보다 높음)는 불량과 관련될 가능성이 있습니다. (근거: ovn02_humidity_max 평균 |SHAP| 0.0572)
- [가설] ovn02_alert_s의 비교 결과(NG 쪽 평균(2428.315 초)이 OK 쪽 평균(2088.987 초)보다 높음)는 불량과 관련될 가능성이 있습니다. (근거: ovn02_alert_s 평균 |SHAP| 0.0565)

## report 29 (B_s14)

# 분석 리포트

- 데이터셋: B_s14 (B)
- 분석 기간: 2026-01-30 18:44 ~ 2026-02-03 10:43 UTC
- 모델: cb-B_s14-fv1-2ebce85b63 (feature_version fv1)
- 실행 시각: 2026-12-11 04:40:39 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.212 | 0.729 | 0.209 | 0.469 | 102 | 385 | 38 | 646 | 0.120 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | grade | 0.1194 |
| 2 | ovn02_humidity_mean | 0.0620 |
| 3 | prs01_maint_h | 0.0508 |
| 4 | ovn02_humidity_max | 0.0333 |
| 5 | ovn02_alert_n | 0.0142 |

상관 묶음 (|r|>0.8 함께 보고):

- grade (합 0.1194)
- ovn02_humidity_mean, ovn02_humidity_max, ovn02_alert_s (합 0.0953)
- prs01_maint_h (합 0.0508)
- ovn01_temperature_max, ovn01_temperature_mean, prs01_temperature_max, prs01_temperature_mean, prs01_humidity_mean, ovn01_humidity_max (합 0.0170)
- ovn02_maint_h, ctg01_maint_h, mix01_maint_h (합 0.0151)

## 요약

- [관측] grade: NG·OK 최빈값이 같음(A). (근거: grade 평균 |SHAP| 0.1194)
- [가설] ovn02_humidity_mean의 비교 결과(NG 쪽 평균(56.150 %RH)이 OK 쪽 평균(51.713 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_mean 평균 |SHAP| 0.0620)
- [가설] prs01_maint_h의 비교 결과(NG 쪽 평균(44.235 시간)이 OK 쪽 평균(41.022 시간)보다 높음)는 불량과 관련될 가능성이 있다. (근거: prs01_maint_h 평균 |SHAP| 0.0508)
- [가설] ovn02_humidity_max의 비교 결과(NG 쪽 평균(61.747 %RH)이 OK 쪽 평균(57.721 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_max 평균 |SHAP| 0.0333)
- [가설] ovn02_alert_n의 비교 결과(NG 쪽 평균(17.337 건)이 OK 쪽 평균(14.987 건)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_alert_n 평균 |SHAP| 0.0142)

## report 30 (B_s15)

# 분석 리포트

- 데이터셋: B_s15 (B)
- 분석 기간: 2026-01-30 15:37 ~ 2026-02-03 22:15 UTC
- 모델: cb-B_s15-fv1-bac1674769 (feature_version fv1)
- 실행 시각: 2026-12-11 05:01:58 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.267 | 0.846 | 0.170 | 0.429 | 121 | 592 | 22 | 447 | 0.121 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | ovn02_humidity_mean | 0.1225 |
| 2 | grade | 0.1217 |
| 3 | prs01_maint_h | 0.0952 |
| 4 | ovn02_alert_s | 0.0555 |
| 5 | supplier_id | 0.0443 |

상관 묶음 (|r|>0.8 함께 보고):

- ovn02_humidity_mean, ovn02_alert_s, ovn02_humidity_max (합 0.1977)
- grade (합 0.1217)
- prs01_maint_h, ovn01_maint_h (합 0.1070)
- mix01_humidity_mean, prs01_temperature_max, ctg01_temperature_max, prs01_temperature_mean, mix01_temperature_mean, mix01_temperature_max (합 0.0521)
- supplier_id (합 0.0443)

## 요약

- [관측] ovn02_humidity_mean: NG 쪽 평균(58.576 %RH)이 OK 쪽 평균(52.972 %RH)보다 높음. (근거: ovn02_humidity_mean 평균 |SHAP| 0.1225)
- [가설] ovn02_humidity_mean의 비교 결과(NG 쪽 평균(58.576 %RH)이 OK 쪽 평균(52.972 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_mean 평균 |SHAP| 0.1225)
- [관측] grade: NG·OK 최빈값이 같음(A). (근거: grade 평균 |SHAP| 0.1217)
- [가설] prs01_maint_h의 비교 결과(NG 쪽 평균(39.237 시간)이 OK 쪽 평균(37.118 시간)보다 높음)는 불량과 관련될 가능성이 있다. (근거: prs01_maint_h 평균 |SHAP| 0.0952)
- [가설] ovn02_alert_s의 비교 결과(NG 쪽 평균(2841.222 초)이 OK 쪽 평균(2248.940 초)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_alert_s 평균 |SHAP| 0.0555)

## report 31 (B_s16)

# 분석 리포트

- 데이터셋: B_s16 (B)
- 분석 기간: 2026-01-30 02:01 ~ 2026-02-03 16:35 UTC
- 모델: cb-B_s16-fv1-56d0ea7f7f (feature_version fv1)
- 실행 시각: 2026-12-11 05:24:28 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.271 | 0.739 | 0.147 | 0.478 | 85 | 493 | 30 | 591 | 0.096 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | prs01_maint_h | 0.1263 |
| 2 | supplier_id | 0.0788 |
| 3 | grade | 0.0453 |
| 4 | ovn02_humidity_mean | 0.0417 |
| 5 | ovn02_humidity_max | 0.0305 |

상관 묶음 (|r|>0.8 함께 보고):

- prs01_maint_h (합 0.1263)
- supplier_id (합 0.0788)
- ovn02_humidity_mean, ovn02_humidity_max (합 0.0721)
- grade (합 0.0453)
- ovn02_temperature_mean, ctg01_temperature_mean, prs01_temperature_max, prs01_humidity_max, mix01_temperature_max, ctg01_humidity_max (합 0.0419)

## 요약

- [관측] prs01_maint_h: NG 쪽 평균(52.004 시간)이 OK 쪽 평균(47.037 시간)보다 높음. (근거: prs01_maint_h 평균 |SHAP| 0.1263)
- [가설] prs01_maint_h의 비교 결과(NG 쪽 평균(52.004 시간)이 OK 쪽 평균(47.037 시간)보다 높음)는 불량과 관련될 가능성이 있다. (근거: prs01_maint_h 평균 |SHAP| 0.1263)
- [관측] supplier_id: NG·OK 최빈값이 다름(NG SUP-C, OK SUP-A). (근거: supplier_id 평균 |SHAP| 0.0788)
- [가설] supplier_id의 비교 결과(NG·OK 최빈값이 다름(NG SUP-C, OK SUP-A))는 불량과 관련될 가능성이 있다. (근거: supplier_id 평균 |SHAP| 0.0788)
- [관측] grade: NG·OK 최빈값이 같음(A). (근거: grade 평균 |SHAP| 0.0453)
- [가설] ovn02_humidity_mean의 비교 결과(NG 쪽 평균(58.054 %RH)이 OK 쪽 평균(49.752 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_mean 평균 |SHAP| 0.0417)
- [가설] ovn02_humidity_max의 비교 결과(NG 쪽 평균(64.024 %RH)이 OK 쪽 평균(55.734 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_max 평균 |SHAP| 0.0305)

## report 32 (B_s17)

# 분석 리포트

- 데이터셋: B_s17 (B)
- 분석 기간: 2026-01-30 11:04 ~ 2026-02-03 12:30 UTC
- 모델: cb-B_s17-fv1-9f2f35f9a8 (feature_version fv1)
- 실행 시각: 2026-12-11 05:49:04 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.279 | 0.688 | 0.199 | 0.492 | 66 | 266 | 30 | 840 | 0.080 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | prs01_maint_h | 0.0934 |
| 2 | ovn02_humidity_mean | 0.0747 |
| 3 | grade | 0.0731 |
| 4 | ovn02_humidity_max | 0.0283 |
| 5 | ovn01_maint_h | 0.0259 |

상관 묶음 (|r|>0.8 함께 보고):

- ovn02_humidity_mean, ovn02_humidity_max (합 0.1031)
- prs01_maint_h (합 0.0934)
- grade (합 0.0731)
- ovn01_maint_h, ins01_maint_h, mix01_maint_h (합 0.0299)
- supplier_id (합 0.0245)

## 요약

- [관측] prs01_maint_h: NG 쪽 평균(35.948 시간)이 OK 쪽 평균(40.597 시간)보다 낮음. (근거: prs01_maint_h 평균 |SHAP| 0.0934)
- [가설] prs01_maint_h의 비교 결과(NG 쪽 평균(35.948 시간)이 OK 쪽 평균(40.597 시간)보다 낮음)는 불량과 관련될 가능성이 있다. (근거: prs01_maint_h 평균 |SHAP| 0.0934)
- [관측] ovn02_humidity_mean: NG 쪽 평균(60.389 %RH)이 OK 쪽 평균(51.164 %RH)보다 높음. (근거: ovn02_humidity_mean 평균 |SHAP| 0.0747)
- [가설] ovn02_humidity_mean의 비교 결과(NG 쪽 평균(60.389 %RH)이 OK 쪽 평균(51.164 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_mean 평균 |SHAP| 0.0747)
- [관측] grade: NG·OK 최빈값이 다름(NG C, OK A). (근거: grade 평균 |SHAP| 0.0731)
- [가설] grade의 비교 결과(NG·OK 최빈값이 다름(NG C, OK A))는 불량과 관련될 가능성이 있다. (근거: grade 평균 |SHAP| 0.0731)
- [관측] ovn02_humidity_max: NG 쪽 평균(65.994 %RH)이 OK 쪽 평균(57.111 %RH)보다 높음. (근거: ovn02_humidity_max 평균 |SHAP| 0.0283)
- [가설] ovn02_humidity_max의 비교 결과(NG 쪽 평균(65.994 %RH)이 OK 쪽 평균(57.111 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_max 평균 |SHAP| 0.0283)

## report 33 (B_s18)

# 분석 리포트

- 데이터셋: B_s18 (B)
- 분석 기간: 2026-01-30 06:36 ~ 2026-02-03 12:52 UTC
- 모델: cb-B_s18-fv1-4bdbe9fdf5 (feature_version fv1)
- 실행 시각: 2026-12-11 06:14:19 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.246 | 0.769 | 0.183 | 0.424 | 90 | 402 | 27 | 676 | 0.098 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | grade | 0.1938 |
| 2 | prs01_maint_h | 0.1345 |
| 3 | ovn02_humidity_mean | 0.0991 |
| 4 | ovn02_humidity_max | 0.0642 |
| 5 | ctg01_maint_h | 0.0399 |

상관 묶음 (|r|>0.8 함께 보고):

- grade (합 0.1938)
- ovn02_humidity_mean, ovn02_humidity_max (합 0.1633)
- prs01_maint_h, ovn02_maint_h (합 0.1471)
- ovn01_humidity_mean, ovn01_humidity_max, ctg01_temperature_mean, mix01_humidity_max, ctg01_humidity_mean, ins01_temperature_max (합 0.0744)
- ctg01_maint_h, ins01_maint_h (합 0.0596)

## 요약

- [관측] grade: NG·OK 최빈값이 같음(A). (근거: grade 평균 |SHAP| 0.1938)
- [가설] prs01_maint_h의 비교 결과(NG 쪽 평균(36.164 시간)이 OK 쪽 평균(29.743 시간)보다 높음)는 불량과 관련될 가능성이 있다. (근거: prs01_maint_h 평균 |SHAP| 0.1345)
- [가설] ovn02_humidity_mean의 비교 결과(NG 쪽 평균(55.926 %RH)이 OK 쪽 평균(49.153 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_mean 평균 |SHAP| 0.0991)
- [가설] ovn02_humidity_max의 비교 결과(NG 쪽 평균(61.779 %RH)이 OK 쪽 평균(55.056 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_max 평균 |SHAP| 0.0642)
- [가설] ctg01_maint_h의 비교 결과(NG 쪽 평균(65.677 시간)이 OK 쪽 평균(75.230 시간)보다 낮음)는 불량과 관련될 가능성이 있다. (근거: ctg01_maint_h 평균 |SHAP| 0.0399)

## report 34 (B_s19)

# 분석 리포트

- 데이터셋: B_s19 (B)
- 분석 기간: 2026-01-30 17:33 ~ 2026-02-03 10:23 UTC
- 모델: cb-B_s19-fv1-e840773907 (feature_version fv1)
- 실행 시각: 2026-12-11 06:38:20 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.207 | 0.775 | 0.171 | 0.426 | 117 | 569 | 34 | 489 | 0.125 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | grade | 0.2118 |
| 2 | prs01_maint_h | 0.1215 |
| 3 | ovn02_humidity_mean | 0.0587 |
| 4 | supplier_id | 0.0450 |
| 5 | ovn02_alert_s | 0.0387 |

상관 묶음 (|r|>0.8 함께 보고):

- grade (합 0.2118)
- prs01_maint_h, ins01_maint_h (합 0.1376)
- ovn02_humidity_mean, ovn02_humidity_max (합 0.0885)
- supplier_id (합 0.0450)
- ovn02_alert_s (합 0.0387)

## 요약

- [관측] grade: NG·OK 최빈값이 같음(A). (근거: grade 평균 |SHAP| 0.2118)
- [가설] prs01_maint_h의 비교 결과(NG 쪽 평균(47.168 시간)이 OK 쪽 평균(38.428 시간)보다 높음)는 불량과 관련될 가능성이 있다. (근거: prs01_maint_h 평균 |SHAP| 0.1215)
- [가설] ovn02_humidity_mean의 비교 결과(NG 쪽 평균(53.196 %RH)이 OK 쪽 평균(50.046 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_mean 평균 |SHAP| 0.0587)
- [가설] supplier_id의 비교 결과(NG·OK 최빈값이 다름(NG SUP-C, OK SUP-A))는 불량과 관련될 가능성이 있다. (근거: supplier_id 평균 |SHAP| 0.0450)
- [가설] ovn02_alert_s의 비교 결과(NG 쪽 평균(2273.070 초)이 OK 쪽 평균(2055.909 초)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_alert_s 평균 |SHAP| 0.0387)

## report 35 (B_s20)

# 분석 리포트

- 데이터셋: B_s20 (B)
- 분석 기간: 2026-01-30 09:54 ~ 2026-02-03 15:43 UTC
- 모델: cb-B_s20-fv1-925f24c0df (feature_version fv1)
- 실행 시각: 2026-12-11 07:03:10 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.216 | 0.808 | 0.120 | 0.359 | 80 | 586 | 19 | 483 | 0.085 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | grade | 0.1633 |
| 2 | ovn02_humidity_mean | 0.1483 |
| 3 | ovn02_alert_s | 0.1243 |
| 4 | prs01_maint_h | 0.1155 |
| 5 | ins01_maint_h | 0.0399 |

상관 묶음 (|r|>0.8 함께 보고):

- ovn02_humidity_mean, ovn02_humidity_max, ovn02_alert_n (합 0.1824)
- grade (합 0.1633)
- ovn02_alert_s (합 0.1243)
- prs01_maint_h (합 0.1155)
- ovn01_humidity_mean, mix01_humidity_mean, prs01_humidity_mean, ins01_temperature_max, prs01_humidity_max, mix01_humidity_max (합 0.1051)

## 요약

- [관측] grade: NG·OK 최빈값이 같음(A). (근거: grade 평균 |SHAP| 0.1633)
- [가설] ovn02_humidity_mean의 비교 결과(NG 쪽 평균(58.549 %RH)이 OK 쪽 평균(51.367 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_mean 평균 |SHAP| 0.1483)
- [가설] ovn02_alert_s의 비교 결과(NG 쪽 평균(2788.373 초)이 OK 쪽 평균(2161.555 초)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_alert_s 평균 |SHAP| 0.1243)
- [가설] prs01_maint_h의 비교 결과(NG 쪽 평균(35.494 시간)이 OK 쪽 평균(38.108 시간)보다 낮음)는 불량과 관련될 가능성이 있다. (근거: prs01_maint_h 평균 |SHAP| 0.1155)
- [가설] ins01_maint_h의 비교 결과(NG 쪽 평균(38.534 시간)이 OK 쪽 평균(41.101 시간)보다 낮음)는 불량과 관련될 가능성이 있다. (근거: ins01_maint_h 평균 |SHAP| 0.0399)

## report 36 (B_s1)

# 분석 리포트

- 데이터셋: B_s1 (B)
- 분석 기간: 2026-01-30 10:14 ~ 2026-02-03 07:38 UTC
- 모델: cb-B_s1-fv1-2ae6b66982 (feature_version fv1)
- 실행 시각: 2026-12-11 07:13:12 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.237 | 0.736 | 0.175 | 0.374 | 81 | 383 | 29 | 700 | 0.092 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | ovn01_maint_h | 0.2406 |
| 2 | grade | 0.2228 |
| 3 | ovn02_humidity_mean | 0.1452 |
| 4 | ovn02_humidity_max | 0.0724 |
| 5 | ovn02_alert_s | 0.0456 |

상관 묶음 (|r|>0.8 함께 보고):

- ovn01_maint_h (합 0.2406)
- ovn02_humidity_mean, ovn02_humidity_max, ovn02_alert_n (합 0.2310)
- grade (합 0.2228)
- mix01_humidity_max, ctg01_temperature_mean, mix01_temperature_mean, ovn01_temperature_max, ctg01_temperature_max, prs01_temperature_mean (합 0.1024)
- prs01_maint_h, ovn02_maint_h (합 0.0667)

## 요약

- [관측] ovn01_maint_h: NG 쪽 평균(80.568 시간)과 OK 쪽 평균(82.478 시간)이 비슷함. (근거: ovn01_maint_h 평균 |SHAP| 0.2406)
- [가설] grade의 비교 결과(NG·OK 최빈값이 다름(NG C, OK A))는 불량과 관련될 가능성이 있다. (근거: grade 평균 |SHAP| 0.2228)
- [가설] ovn02_humidity_mean의 비교 결과(NG 쪽 평균(55.747 %RH)이 OK 쪽 평균(51.364 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_mean 평균 |SHAP| 0.1452)
- [가설] ovn02_humidity_max의 비교 결과(NG 쪽 평균(61.796 %RH)이 OK 쪽 평균(57.237 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_max 평균 |SHAP| 0.0724)
- [가설] ovn02_alert_s의 비교 결과(NG 쪽 평균(2582.600 초)이 OK 쪽 평균(2268.300 초)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_alert_s 평균 |SHAP| 0.0456)

## report 37 (B_s2_adj)

# 분석 리포트

- 데이터셋: B_s2_adj (B)
- 분석 기간: 2026-01-30 07:07 ~ 2026-02-03 06:47 UTC
- 모델: cb-B_s2_adj-fv1-e1efecffe9 (feature_version fv1)
- 실행 시각: 2026-12-11 07:24:40 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.213 | 0.869 | 0.154 | 0.355 | 113 | 620 | 17 | 438 | 0.109 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | grade | 0.1963 |
| 2 | prs01_maint_h | 0.1647 |
| 3 | ovn02_humidity_mean | 0.1381 |
| 4 | ovn02_alert_s | 0.0805 |
| 5 | mix01_maint_h | 0.0477 |

상관 묶음 (|r|>0.8 함께 보고):

- grade (합 0.1963)
- prs01_maint_h, ctg01_maint_h (합 0.1725)
- ovn02_humidity_mean, ovn02_humidity_max (합 0.1682)
- prs01_temperature_mean, ovn01_temperature_mean, prs01_temperature_max, ctg01_temperature_mean, ctg01_humidity_max, ctg01_temperature_max (합 0.1388)
- ovn02_alert_s (합 0.0805)

## 요약

- [관측] grade: NG·OK 최빈값이 같음(A). (근거: grade 평균 |SHAP| 0.1963)
- [가설] prs01_maint_h의 비교 결과(NG 쪽 평균(43.190 시간)이 OK 쪽 평균(36.416 시간)보다 높음)는 불량과 관련될 가능성이 있다. (근거: prs01_maint_h 평균 |SHAP| 0.1647)
- [관측] ovn02_humidity_mean: NG 쪽 평균(50.430 %RH)과 OK 쪽 평균(49.244 %RH)이 비슷함. (근거: ovn02_humidity_mean 평균 |SHAP| 0.1381)
- [가설] ovn02_alert_s의 비교 결과(NG 쪽 평균(2528.684 초)이 OK 쪽 평균(2248.301 초)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_alert_s 평균 |SHAP| 0.0805)
- [가설] mix01_maint_h의 비교 결과(NG 쪽 평균(32.459 시간)이 OK 쪽 평균(29.333 시간)보다 높음)는 불량과 관련될 가능성이 있다. (근거: mix01_maint_h 평균 |SHAP| 0.0477)

## report 38 (B_s3)

# 분석 리포트

- 데이터셋: B_s3 (B)
- 분석 기간: 2026-01-30 13:57 ~ 2026-02-03 16:33 UTC
- 모델: cb-B_s3-fv1-dc02eec7bf (feature_version fv1)
- 실행 시각: 2026-12-11 07:33:04 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.185 | 0.651 | 0.172 | 0.390 | 84 | 403 | 45 | 676 | 0.107 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | grade | 0.2205 |
| 2 | prs01_maint_h | 0.1201 |
| 3 | ovn01_maint_h | 0.1014 |
| 4 | ovn02_humidity_mean | 0.0987 |
| 5 | ovn02_alert_s | 0.0917 |

상관 묶음 (|r|>0.8 함께 보고):

- ovn02_humidity_mean, ovn02_alert_s, ovn02_humidity_max, ovn02_alert_n (합 0.2444)
- grade (합 0.2205)
- prs01_maint_h (합 0.1201)
- ovn01_maint_h (합 0.1014)
- ovn01_temperature_mean, prs01_humidity_max, prs01_temperature_max, mix01_temperature_mean, prs01_temperature_mean, ctg01_humidity_max (합 0.0634)

## 요약

- [관측] grade: NG·OK 최빈값이 같음(A). (근거: grade 평균 |SHAP| 0.2205)
- [관측] prs01_maint_h: NG 쪽 평균(28.229 시간)과 OK 쪽 평균(27.300 시간)이 비슷함. (근거: prs01_maint_h 평균 |SHAP| 0.1201)
- [관측] ovn01_maint_h: NG 쪽 평균(58.609 시간)과 OK 쪽 평균(56.535 시간)이 비슷함. (근거: ovn01_maint_h 평균 |SHAP| 0.1014)
- [가설] ovn02_humidity_mean의 NG 쪽 평균(57.698 %RH)이 OK 쪽 평균(52.451 %RH)보다 높음는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_mean 평균 |SHAP| 0.0987)
- [가설] ovn02_alert_s의 NG 쪽 평균(2713.296 초)이 OK 쪽 평균(2262.250 초)보다 높음는 불량과 관련될 가능성이 있다. (근거: ovn02_alert_s 평균 |SHAP| 0.0917)

## report 39 (B_s4)

# 분석 리포트

- 데이터셋: B_s4 (B)
- 분석 기간: 2026-01-30 17:38 ~ 2026-02-03 11:34 UTC
- 모델: cb-B_s4-fv1-370308a126 (feature_version fv1)
- 실행 시각: 2026-12-11 07:44:33 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.241 | 0.812 | 0.209 | 0.426 | 104 | 393 | 24 | 676 | 0.107 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | grade | 0.2029 |
| 2 | prs01_maint_h | 0.0828 |
| 3 | ovn02_humidity_max | 0.0750 |
| 4 | ovn02_alert_s | 0.0547 |
| 5 | ovn02_humidity_mean | 0.0470 |

상관 묶음 (|r|>0.8 함께 보고):

- grade (합 0.2029)
- ovn02_humidity_max, ovn02_humidity_mean, ovn02_alert_n (합 0.1295)
- prs01_maint_h (합 0.0828)
- ctg01_humidity_mean, ovn01_humidity_mean, ctg01_temperature_max, prs01_humidity_mean, ctg01_temperature_mean, ctg01_humidity_max (합 0.0782)
- ovn02_alert_s (합 0.0547)

## 요약

- [관측] grade: NG·OK 최빈값이 같음(A). (근거: grade 평균 |SHAP| 0.2029)
- [가설] prs01_maint_h의 비교 결과(NG 쪽 평균(33.697 시간)이 OK 쪽 평균(30.756 시간)보다 높음)는 불량과 관련될 가능성이 있다. (근거: prs01_maint_h 평균 |SHAP| 0.0828)
- [가설] ovn02_humidity_max의 비교 결과(NG 쪽 평균(65.162 %RH)이 OK 쪽 평균(56.799 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_max 평균 |SHAP| 0.0750)
- [가설] ovn02_alert_s의 비교 결과(NG 쪽 평균(2932.159 초)이 OK 쪽 평균(2109.186 초)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_alert_s 평균 |SHAP| 0.0547)
- [가설] ovn02_humidity_mean의 비교 결과(NG 쪽 평균(59.588 %RH)이 OK 쪽 평균(51.046 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_mean 평균 |SHAP| 0.0470)

## report 40 (B_s5)

# 분석 리포트

- 데이터셋: B_s5 (B)
- 분석 기간: 2026-01-30 15:11 ~ 2026-02-03 08:05 UTC
- 모델: cb-B_s5-fv1-5e4734611e (feature_version fv1)
- 실행 시각: 2026-12-11 07:52:13 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.214 | 0.882 | 0.134 | 0.418 | 112 | 722 | 15 | 303 | 0.110 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | grade | 0.1304 |
| 2 | ovn02_humidity_mean | 0.0945 |
| 3 | ovn02_humidity_max | 0.0628 |
| 4 | supplier_id | 0.0597 |
| 5 | ovn02_alert_s | 0.0487 |

상관 묶음 (|r|>0.8 함께 보고):

- ovn02_humidity_mean, ovn02_humidity_max (합 0.1573)
- grade (합 0.1304)
- prs01_humidity_mean, ins01_temperature_max, ovn02_temperature_max, mix01_humidity_mean, prs01_temperature_max, prs01_temperature_mean (합 0.0815)
- supplier_id (합 0.0597)
- ovn02_alert_s (합 0.0487)

## 요약

- [관측] grade: NG·OK 최빈값이 같음(A). (근거: grade 평균 |SHAP| 0.1304)
- [가설] ovn02_humidity_mean의 비교 결과(NG 쪽 평균(55.551 %RH)이 OK 쪽 평균(51.101 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_mean 평균 |SHAP| 0.0945)
- [가설] ovn02_humidity_max의 비교 결과(NG 쪽 평균(61.186 %RH)이 OK 쪽 평균(56.997 %RH)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_humidity_max 평균 |SHAP| 0.0628)
- [관측] supplier_id: NG·OK 최빈값이 같음(SUP-C). (근거: supplier_id 평균 |SHAP| 0.0597)
- [가설] ovn02_alert_s의 비교 결과(NG 쪽 평균(2998.372 초)이 OK 쪽 평균(2664.886 초)보다 높음)는 불량과 관련될 가능성이 있다. (근거: ovn02_alert_s 평균 |SHAP| 0.0487)

## report 41 (B_s21)

# 분석 리포트

- 데이터셋: B_s21 (B)
- 분석 기간: 2026-01-30 05:04 ~ 2026-02-03 17:37 UTC
- 모델: cb-B_s21-fv1-f23f4608e4 (feature_version fv1)
- 실행 시각: 2026-12-11 08:30:39 UTC
- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다.
- 고지: 같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. 시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 분석 성능을 뜻하지 않는다.

## 모델 성능 (test, 한 번만 평가)

| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |
|---|---|---|---|---|---|---|---|---|
| 0.286 | 0.688 | 0.194 | 0.485 | 88 | 365 | 40 | 710 | 0.106 |

## 원인 후보 (평균 |SHAP| Top)

| 순위 | Feature | 평균 abs(SHAP) |
|---|---|---|
| 1 | prs01_maint_h | 0.0554 |
| 2 | grade | 0.0498 |
| 3 | ovn02_humidity_mean | 0.0420 |
| 4 | ovn02_humidity_max | 0.0311 |
| 5 | ctg01_dust_fill | 0.0133 |

상관 묶음 (|r|>0.8 함께 보고):

- ovn02_humidity_mean, ovn02_humidity_max (합 0.0732)
- prs01_maint_h, ovn01_maint_h, mix01_maint_h (합 0.0599)
- grade (합 0.0498)
- ctg01_temperature_mean, mix01_temperature_mean, mix01_humidity_mean, ins01_temperature_max, prs01_humidity_max, prs01_temperature_mean (합 0.0210)
- ctg01_dust_fill (합 0.0133)

경고: 표본 충족률 Feature가 상위에 있다 (결측 편향 가능): ctg01_dust_fill

## 요약

- [관측] prs01_maint_h: NG 쪽 평균(26.084 시간)이 OK 쪽 평균(21.475 시간)보다 높음. (근거: prs01_maint_h 평균 |SHAP| 0.0554)
- [관측] grade: NG·OK 최빈값이 다름(NG C, OK A). (근거: grade 평균 |SHAP| 0.0498)
- [관측] ovn02_humidity_mean: NG 쪽 평균(57.314 %RH)이 OK 쪽 평균(50.832 %RH)보다 높음. (근거: ovn02_humidity_mean 평균 |SHAP| 0.0420)
- [관측] ovn02_humidity_max: NG 쪽 평균(62.706 %RH)이 OK 쪽 평균(56.757 %RH)보다 높음. (근거: ovn02_humidity_max 평균 |SHAP| 0.0311)
- [관측] ctg01_dust_fill: NG 쪽 평균(0.963 비율)과 OK 쪽 평균(0.960 비율)이 비슷함. (근거: ctg01_dust_fill 평균 |SHAP| 0.0133)
