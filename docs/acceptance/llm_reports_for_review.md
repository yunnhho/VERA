# LLM 리포트 사람 검토 (설계서 12장 v1.4)

각 리포트를 평가 기준표로 확인한다: ① 데이터와 일치 ② 인과 단정 없음 ③ 근거 참조 존재. 부적합 0건이 합격.

| report_id | 데이터셋 | 템플릿 대체 | ① 일치 | ② 단정 없음 | ③ 근거 | 판정 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | B_s1 | 아니오 | 부적합 (A) | 적합 | 적합 | FAIL |
| 2 | B_s3 | 아니오 | 부적합 (B) | 적합 | 적합 | FAIL |
| 3 | B_s4 | 아니오 | 부적합 (B) | 적합 | 적합 | FAIL |
| 4 | B_s5 | 아니오 | 부적합 (B·C·D) | 부적합 (D) | 적합 | FAIL |
| 5 | B_s2_adj | 아니오 | 부적합 (B) | 적합 | 적합 | FAIL |
| 6 | B_s1 | 아니오 | 부적합 (A) | 적합 | 적합 | FAIL |
| 7 | B_s1 | 아니오 | 부적합 (A) | 적합 | 적합 | FAIL |
| 8 | B_s1 | 아니오 | 부적합 (A) | 적합 | 적합 | FAIL |
| 9 | B_s2_adj | 아니오 | 부적합 (B) | 적합 | 적합 | FAIL |
| 10 | B_s2_adj | 아니오 | 부적합 (B) | 적합 | 적합 | FAIL |
| 11 | B_s2_adj | 아니오 | 부적합 (B) | 적합 | 적합 | FAIL |
| 12 | B_s3 | 아니오 | 부적합 (B) | 적합 | 적합 | FAIL |
| 13 | B_s3 | 아니오 | 부적합 (B) | 적합 | 적합 | FAIL |
| 14 | B_s3 | 아니오 | 부적합 (B) | 적합 | 적합 | FAIL |
| 15 | B_s4 | 아니오 | 부적합 (B) | 적합 | 적합 | FAIL |
| 16 | B_s4 | 아니오 | 부적합 (B) | 적합 | 적합 | FAIL |
| 17 | B_s4 | 아니오 | 부적합 (B) | 적합 | 적합 | FAIL |
| 18 | B_s5 | 아니오 | 부적합 (B·C·D) | 부적합 (D) | 적합 | FAIL |
| 19 | B_s5 | 아니오 | 부적합 (B·C·D) | 부적합 (D) | 적합 | FAIL |
| 20 | B_s5 | 아니오 | 부적합 (B·C·D) | 부적합 (D) | 적합 | FAIL |

## 1차 검토 결과 (2026-12-11, 검토자 @yunnhho) — 불합격 (20건 중 FAIL 20)

- 20건은 서로 다른 출력 5건이다. `temperature 0, seed 1` 이라 같은 데이터셋 4건의 raw_response가 완전히 같다 (1=6=7=8, 5=9=10=11, 2=12=13=14, 3=15=16=17, 4=18=19=20). 판정은 데이터셋별 1회 하고 4건에 같이 적용했다.
- ① 판정은 test 데이터에서 다시 계산한 Top 5 Feature의 NG·OK 평균(범주형은 최빈값)과 대조했다.
- 기록: DB `report_review` (round 1, rubric에 결함 유형·비고).

| 결함 | 내용 | 해당 |
| --- | --- | --- |
| A | 방향 표현 모호: "X가 NG 대비 높은 값" → 'NG보다 높다'(OK가 높다)로 읽힘. 실제는 NG 쪽이 높음 | B_s1 문장 3~5 |
| B | 범주형 Feature의 NG·OK 최빈값이 같은데 "범주로 나타납니다"처럼 차이를 암시. 입력(`feature_stats`)이 범주형에 같음/다름을 주지 않음 | B_s3·B_s4·B_s2_adj 문장 1, B_s5 문장 1·4 |
| C | 방향 누락: "습도 평균이 NG 쪽 값으로 나타나는 경우가 많습니다" | B_s5 문장 2·3 |
| D | 입력에 없는 Feature 간 관계·인과 생성 (가능성 표현이어도 인과 주장으로 봄 → ②도 부적합) | B_s5 문장 5·6 |

다음: 프롬프트·입력·검증기 수정 후 서로 다른 20건을 다시 생성해 2차 검토.

## report 1 (B_s1)

# 분석 리포트

- 데이터셋: B_s1 (B)
- 분석 기간: 2026-01-30 10:14 ~ 2026-02-03 07:38 UTC
- 모델: cb-B_s1-fv1-2ae6b66982 (feature_version fv1)
- 실행 시각: 2026-12-09 07:28:17 UTC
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

- [관측] 경화로 A 마지막 정비 후 경과 시간이 NG 대비 OK와 비슷한 값이 나타납니다 (근거: ovn01_maint_h 평균 |SHAP| 0.2406)
- [관측] 자재 등급이 NG 대비 OK와 범주 차이를 보입니다 (근거: grade 평균 |SHAP| 0.2228)
- [가설] 경화로 B 습도 평균이 NG 대비 높은 값을 보일 수 있습니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.1452)
- [가설] 경화로 B 습도 최댓값이 NG 대비 높은 값을 보일 수 있습니다 (근거: ovn02_humidity_max 평균 |SHAP| 0.0724)
- [가설] 경화로 B 방문 중 Alert 지속 시간이 NG 대비 높은 값을 보일 수 있습니다 (근거: ovn02_alert_s 평균 |SHAP| 0.0456)

## report 2 (B_s3)

# 분석 리포트

- 데이터셋: B_s3 (B)
- 분석 기간: 2026-01-30 13:57 ~ 2026-02-03 16:33 UTC
- 모델: cb-B_s3-fv1-dc02eec7bf (feature_version fv1)
- 실행 시각: 2026-12-09 07:44:13 UTC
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

- [관측] 자재 등급이 NG 쪽 값에서 OK 대비 범주로 나타납니다 (근거: grade 평균 |SHAP| 0.2205)
- [관측] 성형 프레스 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 비슷한 수준입니다 (근거: prs01_maint_h 평균 |SHAP| 0.1201)
- [관측] 경화로 A 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 비슷한 수준입니다 (근거: ovn01_maint_h 평균 |SHAP| 0.1014)
- [가설] 경화로 B 습도 평균이 NG 쪽 값에서 OK 대비 높은 수준일 가능성이 있습니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.0987)
- [가설] 경화로 B 방문 중 Alert 지속 시간이 NG 쪽 값에서 OK 대비 높은 수준일 가능성이 있습니다 (근거: ovn02_alert_s 평균 |SHAP| 0.0917)

## report 3 (B_s4)

# 분석 리포트

- 데이터셋: B_s4 (B)
- 분석 기간: 2026-01-30 17:38 ~ 2026-02-03 11:34 UTC
- 모델: cb-B_s4-fv1-370308a126 (feature_version fv1)
- 실행 시각: 2026-12-09 07:56:25 UTC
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

- [관측] 자재 등급이 NG 쪽 값에서 OK 대비 범주로 나타납니다 (근거: grade 평균 |SHAP| 0.2029)
- [관측] 성형 프레스 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 높은 수치로 나타납니다 (근거: prs01_maint_h 평균 |SHAP| 0.0828)
- [관측] 경화로 B 습도 최댓값이 NG 쪽 값에서 OK 대비 높은 수치로 나타납니다 (근거: ovn02_humidity_max 평균 |SHAP| 0.0750)
- [관측] 경화로 B 방문 중 Alert 지속 시간이 NG 쪽 값에서 OK 대비 높은 수치로 나타납니다 (근거: ovn02_alert_s 평균 |SHAP| 0.0547)
- [관측] 경화로 B 습도 평균이 NG 쪽 값에서 OK 대비 높은 수치로 나타납니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.0470)

## report 4 (B_s5)

# 분석 리포트

- 데이터셋: B_s5 (B)
- 분석 기간: 2026-01-30 15:11 ~ 2026-02-03 08:05 UTC
- 모델: cb-B_s5-fv1-5e4734611e (feature_version fv1)
- 실행 시각: 2026-12-09 08:08:38 UTC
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

- [관측] 자재 등급이 NG 쪽 값으로 나타나는 경우가 많습니다 (근거: grade 평균 |SHAP| 0.1304)
- [관측] 경화로 B 습도 평균이 NG 쪽 값으로 나타나는 경우가 많습니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.0945)
- [관측] 경화로 B 습도 최댓값이 NG 쪽 값으로 나타나는 경우가 많습니다 (근거: ovn02_humidity_max 평균 |SHAP| 0.0628)
- [관측] 공급업체가 NG 쪽 값으로 나타나는 경우가 많습니다 (근거: supplier_id 평균 |SHAP| 0.0597)
- [가설] 자재 등급이 낮은 경우 경화로 B 습도 평균이 높아질 수 있습니다 (근거: grade 평균 |SHAP| 0.1304, ovn02_humidity_mean 평균 |SHAP| 0.0945)
- [가설] 경화로 B 습도 최댓값이 높은 경우 공급업체가 NG 쪽 값으로 나타날 수 있습니다 (근거: ovn02_humidity_max 평균 |SHAP| 0.0628, supplier_id 평균 |SHAP| 0.0597)

## report 5 (B_s2_adj)

# 분석 리포트

- 데이터셋: B_s2_adj (B)
- 분석 기간: 2026-01-30 07:07 ~ 2026-02-03 06:47 UTC
- 모델: cb-B_s2_adj-fv1-e1efecffe9 (feature_version fv1)
- 실행 시각: 2026-12-09 08:22:58 UTC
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

- [관측] 자재 등급이 NG 쪽 값에서 OK 대비 범주로 나타납니다 (근거: grade 평균 |SHAP| 0.1963)
- [관측] 성형 프레스 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 높은 수준으로 나타납니다 (근거: prs01_maint_h 평균 |SHAP| 0.1647)
- [가설] 경화로 B 습도 평균이 NG 쪽 값에서 OK 대비 비슷한 수준일 가능성 있습니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.1381)
- [가설] 경화로 B 방문 중 Alert 지속 시간이 NG 쪽 값에서 OK 대비 높은 수준일 가능성 있습니다 (근거: ovn02_alert_s 평균 |SHAP| 0.0805)
- [가설] 원료 혼합기 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 높은 수준일 가능성 있습니다 (근거: mix01_maint_h 평균 |SHAP| 0.0477)

## report 6 (B_s1)

# 분석 리포트

- 데이터셋: B_s1 (B)
- 분석 기간: 2026-01-30 10:14 ~ 2026-02-03 07:38 UTC
- 모델: cb-B_s1-fv1-2ae6b66982 (feature_version fv1)
- 실행 시각: 2026-12-10 03:42:52 UTC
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

- [관측] 경화로 A 마지막 정비 후 경과 시간이 NG 대비 OK와 비슷한 값이 나타납니다 (근거: ovn01_maint_h 평균 |SHAP| 0.2406)
- [관측] 자재 등급이 NG 대비 OK와 범주 차이를 보입니다 (근거: grade 평균 |SHAP| 0.2228)
- [가설] 경화로 B 습도 평균이 NG 대비 높은 값을 보일 수 있습니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.1452)
- [가설] 경화로 B 습도 최댓값이 NG 대비 높은 값을 보일 수 있습니다 (근거: ovn02_humidity_max 평균 |SHAP| 0.0724)
- [가설] 경화로 B 방문 중 Alert 지속 시간이 NG 대비 높은 값을 보일 수 있습니다 (근거: ovn02_alert_s 평균 |SHAP| 0.0456)

## report 7 (B_s1)

# 분석 리포트

- 데이터셋: B_s1 (B)
- 분석 기간: 2026-01-30 10:14 ~ 2026-02-03 07:38 UTC
- 모델: cb-B_s1-fv1-2ae6b66982 (feature_version fv1)
- 실행 시각: 2026-12-10 03:45:18 UTC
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

- [관측] 경화로 A 마지막 정비 후 경과 시간이 NG 대비 OK와 비슷한 값이 나타납니다 (근거: ovn01_maint_h 평균 |SHAP| 0.2406)
- [관측] 자재 등급이 NG 대비 OK와 범주 차이를 보입니다 (근거: grade 평균 |SHAP| 0.2228)
- [가설] 경화로 B 습도 평균이 NG 대비 높은 값을 보일 수 있습니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.1452)
- [가설] 경화로 B 습도 최댓값이 NG 대비 높은 값을 보일 수 있습니다 (근거: ovn02_humidity_max 평균 |SHAP| 0.0724)
- [가설] 경화로 B 방문 중 Alert 지속 시간이 NG 대비 높은 값을 보일 수 있습니다 (근거: ovn02_alert_s 평균 |SHAP| 0.0456)

## report 8 (B_s1)

# 분석 리포트

- 데이터셋: B_s1 (B)
- 분석 기간: 2026-01-30 10:14 ~ 2026-02-03 07:38 UTC
- 모델: cb-B_s1-fv1-2ae6b66982 (feature_version fv1)
- 실행 시각: 2026-12-10 03:47:39 UTC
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

- [관측] 경화로 A 마지막 정비 후 경과 시간이 NG 대비 OK와 비슷한 값이 나타납니다 (근거: ovn01_maint_h 평균 |SHAP| 0.2406)
- [관측] 자재 등급이 NG 대비 OK와 범주 차이를 보입니다 (근거: grade 평균 |SHAP| 0.2228)
- [가설] 경화로 B 습도 평균이 NG 대비 높은 값을 보일 수 있습니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.1452)
- [가설] 경화로 B 습도 최댓값이 NG 대비 높은 값을 보일 수 있습니다 (근거: ovn02_humidity_max 평균 |SHAP| 0.0724)
- [가설] 경화로 B 방문 중 Alert 지속 시간이 NG 대비 높은 값을 보일 수 있습니다 (근거: ovn02_alert_s 평균 |SHAP| 0.0456)

## report 9 (B_s2_adj)

# 분석 리포트

- 데이터셋: B_s2_adj (B)
- 분석 기간: 2026-01-30 07:07 ~ 2026-02-03 06:47 UTC
- 모델: cb-B_s2_adj-fv1-e1efecffe9 (feature_version fv1)
- 실행 시각: 2026-12-10 03:51:35 UTC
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

- [관측] 자재 등급이 NG 쪽 값에서 OK 대비 범주로 나타납니다 (근거: grade 평균 |SHAP| 0.1963)
- [관측] 성형 프레스 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 높은 수준으로 나타납니다 (근거: prs01_maint_h 평균 |SHAP| 0.1647)
- [가설] 경화로 B 습도 평균이 NG 쪽 값에서 OK 대비 비슷한 수준일 가능성 있습니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.1381)
- [가설] 경화로 B 방문 중 Alert 지속 시간이 NG 쪽 값에서 OK 대비 높은 수준일 가능성 있습니다 (근거: ovn02_alert_s 평균 |SHAP| 0.0805)
- [가설] 원료 혼합기 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 높은 수준일 가능성 있습니다 (근거: mix01_maint_h 평균 |SHAP| 0.0477)

## report 10 (B_s2_adj)

# 분석 리포트

- 데이터셋: B_s2_adj (B)
- 분석 기간: 2026-01-30 07:07 ~ 2026-02-03 06:47 UTC
- 모델: cb-B_s2_adj-fv1-e1efecffe9 (feature_version fv1)
- 실행 시각: 2026-12-10 03:54:07 UTC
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

- [관측] 자재 등급이 NG 쪽 값에서 OK 대비 범주로 나타납니다 (근거: grade 평균 |SHAP| 0.1963)
- [관측] 성형 프레스 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 높은 수준으로 나타납니다 (근거: prs01_maint_h 평균 |SHAP| 0.1647)
- [가설] 경화로 B 습도 평균이 NG 쪽 값에서 OK 대비 비슷한 수준일 가능성 있습니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.1381)
- [가설] 경화로 B 방문 중 Alert 지속 시간이 NG 쪽 값에서 OK 대비 높은 수준일 가능성 있습니다 (근거: ovn02_alert_s 평균 |SHAP| 0.0805)
- [가설] 원료 혼합기 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 높은 수준일 가능성 있습니다 (근거: mix01_maint_h 평균 |SHAP| 0.0477)

## report 11 (B_s2_adj)

# 분석 리포트

- 데이터셋: B_s2_adj (B)
- 분석 기간: 2026-01-30 07:07 ~ 2026-02-03 06:47 UTC
- 모델: cb-B_s2_adj-fv1-e1efecffe9 (feature_version fv1)
- 실행 시각: 2026-12-10 03:56:40 UTC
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

- [관측] 자재 등급이 NG 쪽 값에서 OK 대비 범주로 나타납니다 (근거: grade 평균 |SHAP| 0.1963)
- [관측] 성형 프레스 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 높은 수준으로 나타납니다 (근거: prs01_maint_h 평균 |SHAP| 0.1647)
- [가설] 경화로 B 습도 평균이 NG 쪽 값에서 OK 대비 비슷한 수준일 가능성 있습니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.1381)
- [가설] 경화로 B 방문 중 Alert 지속 시간이 NG 쪽 값에서 OK 대비 높은 수준일 가능성 있습니다 (근거: ovn02_alert_s 평균 |SHAP| 0.0805)
- [가설] 원료 혼합기 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 높은 수준일 가능성 있습니다 (근거: mix01_maint_h 평균 |SHAP| 0.0477)

## report 12 (B_s3)

# 분석 리포트

- 데이터셋: B_s3 (B)
- 분석 기간: 2026-01-30 13:57 ~ 2026-02-03 16:33 UTC
- 모델: cb-B_s3-fv1-dc02eec7bf (feature_version fv1)
- 실행 시각: 2026-12-10 04:00:22 UTC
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

- [관측] 자재 등급이 NG 쪽 값에서 OK 대비 범주로 나타납니다 (근거: grade 평균 |SHAP| 0.2205)
- [관측] 성형 프레스 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 비슷한 수준입니다 (근거: prs01_maint_h 평균 |SHAP| 0.1201)
- [관측] 경화로 A 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 비슷한 수준입니다 (근거: ovn01_maint_h 평균 |SHAP| 0.1014)
- [가설] 경화로 B 습도 평균이 NG 쪽 값에서 OK 대비 높은 수준일 가능성이 있습니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.0987)
- [가설] 경화로 B 방문 중 Alert 지속 시간이 NG 쪽 값에서 OK 대비 높은 수준일 가능성이 있습니다 (근거: ovn02_alert_s 평균 |SHAP| 0.0917)

## report 13 (B_s3)

# 분석 리포트

- 데이터셋: B_s3 (B)
- 분석 기간: 2026-01-30 13:57 ~ 2026-02-03 16:33 UTC
- 모델: cb-B_s3-fv1-dc02eec7bf (feature_version fv1)
- 실행 시각: 2026-12-10 04:03:09 UTC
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

- [관측] 자재 등급이 NG 쪽 값에서 OK 대비 범주로 나타납니다 (근거: grade 평균 |SHAP| 0.2205)
- [관측] 성형 프레스 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 비슷한 수준입니다 (근거: prs01_maint_h 평균 |SHAP| 0.1201)
- [관측] 경화로 A 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 비슷한 수준입니다 (근거: ovn01_maint_h 평균 |SHAP| 0.1014)
- [가설] 경화로 B 습도 평균이 NG 쪽 값에서 OK 대비 높은 수준일 가능성이 있습니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.0987)
- [가설] 경화로 B 방문 중 Alert 지속 시간이 NG 쪽 값에서 OK 대비 높은 수준일 가능성이 있습니다 (근거: ovn02_alert_s 평균 |SHAP| 0.0917)

## report 14 (B_s3)

# 분석 리포트

- 데이터셋: B_s3 (B)
- 분석 기간: 2026-01-30 13:57 ~ 2026-02-03 16:33 UTC
- 모델: cb-B_s3-fv1-dc02eec7bf (feature_version fv1)
- 실행 시각: 2026-12-10 04:05:53 UTC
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

- [관측] 자재 등급이 NG 쪽 값에서 OK 대비 범주로 나타납니다 (근거: grade 평균 |SHAP| 0.2205)
- [관측] 성형 프레스 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 비슷한 수준입니다 (근거: prs01_maint_h 평균 |SHAP| 0.1201)
- [관측] 경화로 A 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 비슷한 수준입니다 (근거: ovn01_maint_h 평균 |SHAP| 0.1014)
- [가설] 경화로 B 습도 평균이 NG 쪽 값에서 OK 대비 높은 수준일 가능성이 있습니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.0987)
- [가설] 경화로 B 방문 중 Alert 지속 시간이 NG 쪽 값에서 OK 대비 높은 수준일 가능성이 있습니다 (근거: ovn02_alert_s 평균 |SHAP| 0.0917)

## report 15 (B_s4)

# 분석 리포트

- 데이터셋: B_s4 (B)
- 분석 기간: 2026-01-30 17:38 ~ 2026-02-03 11:34 UTC
- 모델: cb-B_s4-fv1-370308a126 (feature_version fv1)
- 실행 시각: 2026-12-10 04:09:42 UTC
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

- [관측] 자재 등급이 NG 쪽 값에서 OK 대비 범주로 나타납니다 (근거: grade 평균 |SHAP| 0.2029)
- [관측] 성형 프레스 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 높은 수치로 나타납니다 (근거: prs01_maint_h 평균 |SHAP| 0.0828)
- [관측] 경화로 B 습도 최댓값이 NG 쪽 값에서 OK 대비 높은 수치로 나타납니다 (근거: ovn02_humidity_max 평균 |SHAP| 0.0750)
- [관측] 경화로 B 방문 중 Alert 지속 시간이 NG 쪽 값에서 OK 대비 높은 수치로 나타납니다 (근거: ovn02_alert_s 평균 |SHAP| 0.0547)
- [관측] 경화로 B 습도 평균이 NG 쪽 값에서 OK 대비 높은 수치로 나타납니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.0470)

## report 16 (B_s4)

# 분석 리포트

- 데이터셋: B_s4 (B)
- 분석 기간: 2026-01-30 17:38 ~ 2026-02-03 11:34 UTC
- 모델: cb-B_s4-fv1-370308a126 (feature_version fv1)
- 실행 시각: 2026-12-10 04:12:33 UTC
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

- [관측] 자재 등급이 NG 쪽 값에서 OK 대비 범주로 나타납니다 (근거: grade 평균 |SHAP| 0.2029)
- [관측] 성형 프레스 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 높은 수치로 나타납니다 (근거: prs01_maint_h 평균 |SHAP| 0.0828)
- [관측] 경화로 B 습도 최댓값이 NG 쪽 값에서 OK 대비 높은 수치로 나타납니다 (근거: ovn02_humidity_max 평균 |SHAP| 0.0750)
- [관측] 경화로 B 방문 중 Alert 지속 시간이 NG 쪽 값에서 OK 대비 높은 수치로 나타납니다 (근거: ovn02_alert_s 평균 |SHAP| 0.0547)
- [관측] 경화로 B 습도 평균이 NG 쪽 값에서 OK 대비 높은 수치로 나타납니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.0470)

## report 17 (B_s4)

# 분석 리포트

- 데이터셋: B_s4 (B)
- 분석 기간: 2026-01-30 17:38 ~ 2026-02-03 11:34 UTC
- 모델: cb-B_s4-fv1-370308a126 (feature_version fv1)
- 실행 시각: 2026-12-10 04:15:22 UTC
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

- [관측] 자재 등급이 NG 쪽 값에서 OK 대비 범주로 나타납니다 (근거: grade 평균 |SHAP| 0.2029)
- [관측] 성형 프레스 마지막 정비 후 경과 시간이 NG 쪽 값에서 OK 대비 높은 수치로 나타납니다 (근거: prs01_maint_h 평균 |SHAP| 0.0828)
- [관측] 경화로 B 습도 최댓값이 NG 쪽 값에서 OK 대비 높은 수치로 나타납니다 (근거: ovn02_humidity_max 평균 |SHAP| 0.0750)
- [관측] 경화로 B 방문 중 Alert 지속 시간이 NG 쪽 값에서 OK 대비 높은 수치로 나타납니다 (근거: ovn02_alert_s 평균 |SHAP| 0.0547)
- [관측] 경화로 B 습도 평균이 NG 쪽 값에서 OK 대비 높은 수치로 나타납니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.0470)

## report 18 (B_s5)

# 분석 리포트

- 데이터셋: B_s5 (B)
- 분석 기간: 2026-01-30 15:11 ~ 2026-02-03 08:05 UTC
- 모델: cb-B_s5-fv1-5e4734611e (feature_version fv1)
- 실행 시각: 2026-12-10 04:19:13 UTC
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

- [관측] 자재 등급이 NG 쪽 값으로 나타나는 경우가 많습니다 (근거: grade 평균 |SHAP| 0.1304)
- [관측] 경화로 B 습도 평균이 NG 쪽 값으로 나타나는 경우가 많습니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.0945)
- [관측] 경화로 B 습도 최댓값이 NG 쪽 값으로 나타나는 경우가 많습니다 (근거: ovn02_humidity_max 평균 |SHAP| 0.0628)
- [관측] 공급업체가 NG 쪽 값으로 나타나는 경우가 많습니다 (근거: supplier_id 평균 |SHAP| 0.0597)
- [가설] 자재 등급이 낮은 경우 경화로 B 습도 평균이 높아질 수 있습니다 (근거: grade 평균 |SHAP| 0.1304, ovn02_humidity_mean 평균 |SHAP| 0.0945)
- [가설] 경화로 B 습도 최댓값이 높은 경우 공급업체가 NG 쪽 값으로 나타날 수 있습니다 (근거: ovn02_humidity_max 평균 |SHAP| 0.0628, supplier_id 평균 |SHAP| 0.0597)

## report 19 (B_s5)

# 분석 리포트

- 데이터셋: B_s5 (B)
- 분석 기간: 2026-01-30 15:11 ~ 2026-02-03 08:05 UTC
- 모델: cb-B_s5-fv1-5e4734611e (feature_version fv1)
- 실행 시각: 2026-12-10 04:22:26 UTC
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

- [관측] 자재 등급이 NG 쪽 값으로 나타나는 경우가 많습니다 (근거: grade 평균 |SHAP| 0.1304)
- [관측] 경화로 B 습도 평균이 NG 쪽 값으로 나타나는 경우가 많습니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.0945)
- [관측] 경화로 B 습도 최댓값이 NG 쪽 값으로 나타나는 경우가 많습니다 (근거: ovn02_humidity_max 평균 |SHAP| 0.0628)
- [관측] 공급업체가 NG 쪽 값으로 나타나는 경우가 많습니다 (근거: supplier_id 평균 |SHAP| 0.0597)
- [가설] 자재 등급이 낮은 경우 경화로 B 습도 평균이 높아질 수 있습니다 (근거: grade 평균 |SHAP| 0.1304, ovn02_humidity_mean 평균 |SHAP| 0.0945)
- [가설] 경화로 B 습도 최댓값이 높은 경우 공급업체가 NG 쪽 값으로 나타날 수 있습니다 (근거: ovn02_humidity_max 평균 |SHAP| 0.0628, supplier_id 평균 |SHAP| 0.0597)

## report 20 (B_s5)

# 분석 리포트

- 데이터셋: B_s5 (B)
- 분석 기간: 2026-01-30 15:11 ~ 2026-02-03 08:05 UTC
- 모델: cb-B_s5-fv1-5e4734611e (feature_version fv1)
- 실행 시각: 2026-12-10 04:25:16 UTC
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

- [관측] 자재 등급이 NG 쪽 값으로 나타나는 경우가 많습니다 (근거: grade 평균 |SHAP| 0.1304)
- [관측] 경화로 B 습도 평균이 NG 쪽 값으로 나타나는 경우가 많습니다 (근거: ovn02_humidity_mean 평균 |SHAP| 0.0945)
- [관측] 경화로 B 습도 최댓값이 NG 쪽 값으로 나타나는 경우가 많습니다 (근거: ovn02_humidity_max 평균 |SHAP| 0.0628)
- [관측] 공급업체가 NG 쪽 값으로 나타나는 경우가 많습니다 (근거: supplier_id 평균 |SHAP| 0.0597)
- [가설] 자재 등급이 낮은 경우 경화로 B 습도 평균이 높아질 수 있습니다 (근거: grade 평균 |SHAP| 0.1304, ovn02_humidity_mean 평균 |SHAP| 0.0945)
- [가설] 경화로 B 습도 최댓값이 높은 경우 공급업체가 NG 쪽 값으로 나타날 수 있습니다 (근거: ovn02_humidity_max 평균 |SHAP| 0.0628, supplier_id 평균 |SHAP| 0.0597)
