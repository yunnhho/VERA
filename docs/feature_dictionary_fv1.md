# Feature 사전 fv1

cutoff = 제품의 최초 AI 검사 captured_at. 코드: `pilot/analysis/features.py` (이 문서는 코드에서 생성).

| name | dtype | source | join key | window | agg | unit | missing | description |
|---|---|---|---|---|---|---|---|---|
| supplier_id | cat | material_lot.supplier_id | product.lot_id | - | - | - | 없으면 NA | 공급업체 |
| grade | cat | material_lot.grade | product.lot_id | - | - | - | 없으면 NA | 자재 등급 |
| shift | cat | product.shift | product_id | - | - | - | 없으면 NA | 교대조 |
| step3_equipment | cat | product_process.equipment_id (step 3) | product_id | in_ts < cutoff | - | - | 방문 전이면 NA | 경화 공정에 쓴 설비 |
| mix01_temperature_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | degC | 표본<50% 또는 미방문이면 NULL | EQ-MIX-01 temperature mean |
| mix01_temperature_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | degC | 표본<50% 또는 미방문이면 NULL | EQ-MIX-01 temperature max |
| mix01_temperature_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-MIX-01 temperature 표본 충족률 |
| mix01_humidity_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | %RH | 표본<50% 또는 미방문이면 NULL | EQ-MIX-01 humidity mean |
| mix01_humidity_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | %RH | 표본<50% 또는 미방문이면 NULL | EQ-MIX-01 humidity max |
| mix01_humidity_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-MIX-01 humidity 표본 충족률 |
| mix01_dust_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | ug/m3 | 표본<50% 또는 미방문이면 NULL | EQ-MIX-01 dust mean |
| mix01_dust_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | ug/m3 | 표본<50% 또는 미방문이면 NULL | EQ-MIX-01 dust max |
| mix01_dust_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-MIX-01 dust 표본 충족률 |
| mix01_vibration_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | mm/s | 표본<50% 또는 미방문이면 NULL | EQ-MIX-01 vibration mean |
| mix01_vibration_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | mm/s | 표본<50% 또는 미방문이면 NULL | EQ-MIX-01 vibration max |
| mix01_vibration_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-MIX-01 vibration 표본 충족률 |
| prs01_temperature_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | degC | 표본<50% 또는 미방문이면 NULL | EQ-PRS-01 temperature mean |
| prs01_temperature_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | degC | 표본<50% 또는 미방문이면 NULL | EQ-PRS-01 temperature max |
| prs01_temperature_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-PRS-01 temperature 표본 충족률 |
| prs01_humidity_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | %RH | 표본<50% 또는 미방문이면 NULL | EQ-PRS-01 humidity mean |
| prs01_humidity_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | %RH | 표본<50% 또는 미방문이면 NULL | EQ-PRS-01 humidity max |
| prs01_humidity_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-PRS-01 humidity 표본 충족률 |
| prs01_dust_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | ug/m3 | 표본<50% 또는 미방문이면 NULL | EQ-PRS-01 dust mean |
| prs01_dust_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | ug/m3 | 표본<50% 또는 미방문이면 NULL | EQ-PRS-01 dust max |
| prs01_dust_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-PRS-01 dust 표본 충족률 |
| prs01_vibration_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | mm/s | 표본<50% 또는 미방문이면 NULL | EQ-PRS-01 vibration mean |
| prs01_vibration_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | mm/s | 표본<50% 또는 미방문이면 NULL | EQ-PRS-01 vibration max |
| prs01_vibration_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-PRS-01 vibration 표본 충족률 |
| ovn01_temperature_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | degC | 표본<50% 또는 미방문이면 NULL | EQ-OVN-01 temperature mean |
| ovn01_temperature_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | degC | 표본<50% 또는 미방문이면 NULL | EQ-OVN-01 temperature max |
| ovn01_temperature_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-OVN-01 temperature 표본 충족률 |
| ovn01_humidity_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | %RH | 표본<50% 또는 미방문이면 NULL | EQ-OVN-01 humidity mean |
| ovn01_humidity_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | %RH | 표본<50% 또는 미방문이면 NULL | EQ-OVN-01 humidity max |
| ovn01_humidity_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-OVN-01 humidity 표본 충족률 |
| ovn01_dust_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | ug/m3 | 표본<50% 또는 미방문이면 NULL | EQ-OVN-01 dust mean |
| ovn01_dust_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | ug/m3 | 표본<50% 또는 미방문이면 NULL | EQ-OVN-01 dust max |
| ovn01_dust_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-OVN-01 dust 표본 충족률 |
| ovn01_vibration_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | mm/s | 표본<50% 또는 미방문이면 NULL | EQ-OVN-01 vibration mean |
| ovn01_vibration_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | mm/s | 표본<50% 또는 미방문이면 NULL | EQ-OVN-01 vibration max |
| ovn01_vibration_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-OVN-01 vibration 표본 충족률 |
| ovn02_temperature_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | degC | 표본<50% 또는 미방문이면 NULL | EQ-OVN-02 temperature mean |
| ovn02_temperature_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | degC | 표본<50% 또는 미방문이면 NULL | EQ-OVN-02 temperature max |
| ovn02_temperature_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-OVN-02 temperature 표본 충족률 |
| ovn02_humidity_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | %RH | 표본<50% 또는 미방문이면 NULL | EQ-OVN-02 humidity mean |
| ovn02_humidity_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | %RH | 표본<50% 또는 미방문이면 NULL | EQ-OVN-02 humidity max |
| ovn02_humidity_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-OVN-02 humidity 표본 충족률 |
| ovn02_dust_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | ug/m3 | 표본<50% 또는 미방문이면 NULL | EQ-OVN-02 dust mean |
| ovn02_dust_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | ug/m3 | 표본<50% 또는 미방문이면 NULL | EQ-OVN-02 dust max |
| ovn02_dust_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-OVN-02 dust 표본 충족률 |
| ovn02_vibration_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | mm/s | 표본<50% 또는 미방문이면 NULL | EQ-OVN-02 vibration mean |
| ovn02_vibration_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | mm/s | 표본<50% 또는 미방문이면 NULL | EQ-OVN-02 vibration max |
| ovn02_vibration_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-OVN-02 vibration 표본 충족률 |
| ctg01_temperature_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | degC | 표본<50% 또는 미방문이면 NULL | EQ-CTG-01 temperature mean |
| ctg01_temperature_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | degC | 표본<50% 또는 미방문이면 NULL | EQ-CTG-01 temperature max |
| ctg01_temperature_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-CTG-01 temperature 표본 충족률 |
| ctg01_humidity_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | %RH | 표본<50% 또는 미방문이면 NULL | EQ-CTG-01 humidity mean |
| ctg01_humidity_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | %RH | 표본<50% 또는 미방문이면 NULL | EQ-CTG-01 humidity max |
| ctg01_humidity_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-CTG-01 humidity 표본 충족률 |
| ctg01_dust_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | ug/m3 | 표본<50% 또는 미방문이면 NULL | EQ-CTG-01 dust mean |
| ctg01_dust_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | ug/m3 | 표본<50% 또는 미방문이면 NULL | EQ-CTG-01 dust max |
| ctg01_dust_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-CTG-01 dust 표본 충족률 |
| ctg01_vibration_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | mm/s | 표본<50% 또는 미방문이면 NULL | EQ-CTG-01 vibration mean |
| ctg01_vibration_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | mm/s | 표본<50% 또는 미방문이면 NULL | EQ-CTG-01 vibration max |
| ctg01_vibration_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-CTG-01 vibration 표본 충족률 |
| ins01_temperature_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | degC | 표본<50% 또는 미방문이면 NULL | EQ-INS-01 temperature mean |
| ins01_temperature_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | degC | 표본<50% 또는 미방문이면 NULL | EQ-INS-01 temperature max |
| ins01_temperature_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-INS-01 temperature 표본 충족률 |
| ins01_humidity_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | %RH | 표본<50% 또는 미방문이면 NULL | EQ-INS-01 humidity mean |
| ins01_humidity_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | %RH | 표본<50% 또는 미방문이면 NULL | EQ-INS-01 humidity max |
| ins01_humidity_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-INS-01 humidity 표본 충족률 |
| ins01_dust_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | ug/m3 | 표본<50% 또는 미방문이면 NULL | EQ-INS-01 dust mean |
| ins01_dust_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | ug/m3 | 표본<50% 또는 미방문이면 NULL | EQ-INS-01 dust max |
| ins01_dust_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-INS-01 dust 표본 충족률 |
| ins01_vibration_mean | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | mean | mm/s | 표본<50% 또는 미방문이면 NULL | EQ-INS-01 vibration mean |
| ins01_vibration_max | num | sensor_reading.value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | max | mm/s | 표본<50% 또는 미방문이면 NULL | EQ-INS-01 vibration max |
| ins01_vibration_fill | num | sensor_reading | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-INS-01 vibration 표본 충족률 |
| mix01_mix_speed_mean | num | process_param.actual_value/set_value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | avg(actual) | rpm | 표본<50% 또는 미방문이면 NULL | EQ-MIX-01 mix_speed 평균 실측 |
| mix01_mix_speed_std | num | process_param.actual_value/set_value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | stddev_samp(actual) | rpm | 표본<50% 또는 미방문이면 NULL | EQ-MIX-01 mix_speed 표준편차 |
| mix01_mix_speed_dev | num | process_param.actual_value/set_value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | avg(abs(actual - set)) | rpm | 표본<50% 또는 미방문이면 NULL | EQ-MIX-01 mix_speed 설정 대비 평균 절대 편차 |
| mix01_mix_speed_fill | num | process_param | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-MIX-01 mix_speed 표본 충족률 |
| prs01_press_pressure_mean | num | process_param.actual_value/set_value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | avg(actual) | MPa | 표본<50% 또는 미방문이면 NULL | EQ-PRS-01 press_pressure 평균 실측 |
| prs01_press_pressure_std | num | process_param.actual_value/set_value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | stddev_samp(actual) | MPa | 표본<50% 또는 미방문이면 NULL | EQ-PRS-01 press_pressure 표준편차 |
| prs01_press_pressure_dev | num | process_param.actual_value/set_value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | avg(abs(actual - set)) | MPa | 표본<50% 또는 미방문이면 NULL | EQ-PRS-01 press_pressure 설정 대비 평균 절대 편차 |
| prs01_press_pressure_fill | num | process_param | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-PRS-01 press_pressure 표본 충족률 |
| ovn01_oven_temp_mean | num | process_param.actual_value/set_value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | avg(actual) | degC | 표본<50% 또는 미방문이면 NULL | EQ-OVN-01 oven_temp 평균 실측 |
| ovn01_oven_temp_std | num | process_param.actual_value/set_value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | stddev_samp(actual) | degC | 표본<50% 또는 미방문이면 NULL | EQ-OVN-01 oven_temp 표준편차 |
| ovn01_oven_temp_dev | num | process_param.actual_value/set_value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | avg(abs(actual - set)) | degC | 표본<50% 또는 미방문이면 NULL | EQ-OVN-01 oven_temp 설정 대비 평균 절대 편차 |
| ovn01_oven_temp_fill | num | process_param | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-OVN-01 oven_temp 표본 충족률 |
| ovn02_oven_temp_mean | num | process_param.actual_value/set_value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | avg(actual) | degC | 표본<50% 또는 미방문이면 NULL | EQ-OVN-02 oven_temp 평균 실측 |
| ovn02_oven_temp_std | num | process_param.actual_value/set_value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | stddev_samp(actual) | degC | 표본<50% 또는 미방문이면 NULL | EQ-OVN-02 oven_temp 표준편차 |
| ovn02_oven_temp_dev | num | process_param.actual_value/set_value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | avg(abs(actual - set)) | degC | 표본<50% 또는 미방문이면 NULL | EQ-OVN-02 oven_temp 설정 대비 평균 절대 편차 |
| ovn02_oven_temp_fill | num | process_param | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-OVN-02 oven_temp 표본 충족률 |
| ctg01_coating_speed_mean | num | process_param.actual_value/set_value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | avg(actual) | m/min | 표본<50% 또는 미방문이면 NULL | EQ-CTG-01 coating_speed 평균 실측 |
| ctg01_coating_speed_std | num | process_param.actual_value/set_value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | stddev_samp(actual) | m/min | 표본<50% 또는 미방문이면 NULL | EQ-CTG-01 coating_speed 표준편차 |
| ctg01_coating_speed_dev | num | process_param.actual_value/set_value | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | avg(abs(actual - set)) | m/min | 표본<50% 또는 미방문이면 NULL | EQ-CTG-01 coating_speed 설정 대비 평균 절대 편차 |
| ctg01_coating_speed_fill | num | process_param | dataset_id+equipment_id | [in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff | min(1, n / (구간초/측정주기)) | ratio | 미방문이면 NULL | EQ-CTG-01 coating_speed 표본 충족률 |
| mix01_maint_h | num | maintenance_log.ts | dataset_id+equipment_id | ts<=cutoff AND recorded_at<=cutoff | cutoff - max(ts) | hour | 정비 없으면 NULL | EQ-MIX-01 마지막 정비 후 경과 시간 |
| mix01_alert_n | num | alert | dataset_id+equipment_id | start_ts<=cutoff AND detected_at<=cutoff, 방문 구간과 겹침 | count | count | 미방문이면 NULL | EQ-MIX-01 방문 중 Alert 건수 |
| mix01_alert_s | num | alert | dataset_id+equipment_id | [start_ts, min(end_ts, cutoff)] 와 방문 구간의 겹침 | sum(duration) | s | 미방문이면 NULL | EQ-MIX-01 방문 중 Alert 지속 시간 |
| prs01_maint_h | num | maintenance_log.ts | dataset_id+equipment_id | ts<=cutoff AND recorded_at<=cutoff | cutoff - max(ts) | hour | 정비 없으면 NULL | EQ-PRS-01 마지막 정비 후 경과 시간 |
| prs01_alert_n | num | alert | dataset_id+equipment_id | start_ts<=cutoff AND detected_at<=cutoff, 방문 구간과 겹침 | count | count | 미방문이면 NULL | EQ-PRS-01 방문 중 Alert 건수 |
| prs01_alert_s | num | alert | dataset_id+equipment_id | [start_ts, min(end_ts, cutoff)] 와 방문 구간의 겹침 | sum(duration) | s | 미방문이면 NULL | EQ-PRS-01 방문 중 Alert 지속 시간 |
| ovn01_maint_h | num | maintenance_log.ts | dataset_id+equipment_id | ts<=cutoff AND recorded_at<=cutoff | cutoff - max(ts) | hour | 정비 없으면 NULL | EQ-OVN-01 마지막 정비 후 경과 시간 |
| ovn01_alert_n | num | alert | dataset_id+equipment_id | start_ts<=cutoff AND detected_at<=cutoff, 방문 구간과 겹침 | count | count | 미방문이면 NULL | EQ-OVN-01 방문 중 Alert 건수 |
| ovn01_alert_s | num | alert | dataset_id+equipment_id | [start_ts, min(end_ts, cutoff)] 와 방문 구간의 겹침 | sum(duration) | s | 미방문이면 NULL | EQ-OVN-01 방문 중 Alert 지속 시간 |
| ovn02_maint_h | num | maintenance_log.ts | dataset_id+equipment_id | ts<=cutoff AND recorded_at<=cutoff | cutoff - max(ts) | hour | 정비 없으면 NULL | EQ-OVN-02 마지막 정비 후 경과 시간 |
| ovn02_alert_n | num | alert | dataset_id+equipment_id | start_ts<=cutoff AND detected_at<=cutoff, 방문 구간과 겹침 | count | count | 미방문이면 NULL | EQ-OVN-02 방문 중 Alert 건수 |
| ovn02_alert_s | num | alert | dataset_id+equipment_id | [start_ts, min(end_ts, cutoff)] 와 방문 구간의 겹침 | sum(duration) | s | 미방문이면 NULL | EQ-OVN-02 방문 중 Alert 지속 시간 |
| ctg01_maint_h | num | maintenance_log.ts | dataset_id+equipment_id | ts<=cutoff AND recorded_at<=cutoff | cutoff - max(ts) | hour | 정비 없으면 NULL | EQ-CTG-01 마지막 정비 후 경과 시간 |
| ctg01_alert_n | num | alert | dataset_id+equipment_id | start_ts<=cutoff AND detected_at<=cutoff, 방문 구간과 겹침 | count | count | 미방문이면 NULL | EQ-CTG-01 방문 중 Alert 건수 |
| ctg01_alert_s | num | alert | dataset_id+equipment_id | [start_ts, min(end_ts, cutoff)] 와 방문 구간의 겹침 | sum(duration) | s | 미방문이면 NULL | EQ-CTG-01 방문 중 Alert 지속 시간 |
| ins01_maint_h | num | maintenance_log.ts | dataset_id+equipment_id | ts<=cutoff AND recorded_at<=cutoff | cutoff - max(ts) | hour | 정비 없으면 NULL | EQ-INS-01 마지막 정비 후 경과 시간 |
| ins01_alert_n | num | alert | dataset_id+equipment_id | start_ts<=cutoff AND detected_at<=cutoff, 방문 구간과 겹침 | count | count | 미방문이면 NULL | EQ-INS-01 방문 중 Alert 건수 |
| ins01_alert_s | num | alert | dataset_id+equipment_id | [start_ts, min(end_ts, cutoff)] 와 방문 구간의 겹침 | sum(duration) | s | 미방문이면 NULL | EQ-INS-01 방문 중 Alert 지속 시간 |

```json
[
 {
  "name": "supplier_id",
  "dtype": "cat",
  "source": "material_lot.supplier_id",
  "join_key": "product.lot_id",
  "window": "-",
  "agg": "-",
  "unit": "-",
  "missing": "없으면 NA",
  "description": "공급업체"
 },
 {
  "name": "grade",
  "dtype": "cat",
  "source": "material_lot.grade",
  "join_key": "product.lot_id",
  "window": "-",
  "agg": "-",
  "unit": "-",
  "missing": "없으면 NA",
  "description": "자재 등급"
 },
 {
  "name": "shift",
  "dtype": "cat",
  "source": "product.shift",
  "join_key": "product_id",
  "window": "-",
  "agg": "-",
  "unit": "-",
  "missing": "없으면 NA",
  "description": "교대조"
 },
 {
  "name": "step3_equipment",
  "dtype": "cat",
  "source": "product_process.equipment_id (step 3)",
  "join_key": "product_id",
  "window": "in_ts < cutoff",
  "agg": "-",
  "unit": "-",
  "missing": "방문 전이면 NA",
  "description": "경화 공정에 쓴 설비"
 },
 {
  "name": "mix01_temperature_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-MIX-01 temperature mean"
 },
 {
  "name": "mix01_temperature_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-MIX-01 temperature max"
 },
 {
  "name": "mix01_temperature_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-MIX-01 temperature 표본 충족률"
 },
 {
  "name": "mix01_humidity_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "%RH",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-MIX-01 humidity mean"
 },
 {
  "name": "mix01_humidity_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "%RH",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-MIX-01 humidity max"
 },
 {
  "name": "mix01_humidity_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-MIX-01 humidity 표본 충족률"
 },
 {
  "name": "mix01_dust_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "ug/m3",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-MIX-01 dust mean"
 },
 {
  "name": "mix01_dust_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "ug/m3",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-MIX-01 dust max"
 },
 {
  "name": "mix01_dust_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-MIX-01 dust 표본 충족률"
 },
 {
  "name": "mix01_vibration_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "mm/s",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-MIX-01 vibration mean"
 },
 {
  "name": "mix01_vibration_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "mm/s",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-MIX-01 vibration max"
 },
 {
  "name": "mix01_vibration_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-MIX-01 vibration 표본 충족률"
 },
 {
  "name": "prs01_temperature_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-PRS-01 temperature mean"
 },
 {
  "name": "prs01_temperature_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-PRS-01 temperature max"
 },
 {
  "name": "prs01_temperature_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-PRS-01 temperature 표본 충족률"
 },
 {
  "name": "prs01_humidity_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "%RH",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-PRS-01 humidity mean"
 },
 {
  "name": "prs01_humidity_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "%RH",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-PRS-01 humidity max"
 },
 {
  "name": "prs01_humidity_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-PRS-01 humidity 표본 충족률"
 },
 {
  "name": "prs01_dust_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "ug/m3",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-PRS-01 dust mean"
 },
 {
  "name": "prs01_dust_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "ug/m3",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-PRS-01 dust max"
 },
 {
  "name": "prs01_dust_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-PRS-01 dust 표본 충족률"
 },
 {
  "name": "prs01_vibration_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "mm/s",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-PRS-01 vibration mean"
 },
 {
  "name": "prs01_vibration_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "mm/s",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-PRS-01 vibration max"
 },
 {
  "name": "prs01_vibration_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-PRS-01 vibration 표본 충족률"
 },
 {
  "name": "ovn01_temperature_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-01 temperature mean"
 },
 {
  "name": "ovn01_temperature_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-01 temperature max"
 },
 {
  "name": "ovn01_temperature_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-OVN-01 temperature 표본 충족률"
 },
 {
  "name": "ovn01_humidity_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "%RH",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-01 humidity mean"
 },
 {
  "name": "ovn01_humidity_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "%RH",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-01 humidity max"
 },
 {
  "name": "ovn01_humidity_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-OVN-01 humidity 표본 충족률"
 },
 {
  "name": "ovn01_dust_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "ug/m3",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-01 dust mean"
 },
 {
  "name": "ovn01_dust_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "ug/m3",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-01 dust max"
 },
 {
  "name": "ovn01_dust_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-OVN-01 dust 표본 충족률"
 },
 {
  "name": "ovn01_vibration_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "mm/s",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-01 vibration mean"
 },
 {
  "name": "ovn01_vibration_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "mm/s",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-01 vibration max"
 },
 {
  "name": "ovn01_vibration_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-OVN-01 vibration 표본 충족률"
 },
 {
  "name": "ovn02_temperature_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-02 temperature mean"
 },
 {
  "name": "ovn02_temperature_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-02 temperature max"
 },
 {
  "name": "ovn02_temperature_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-OVN-02 temperature 표본 충족률"
 },
 {
  "name": "ovn02_humidity_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "%RH",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-02 humidity mean"
 },
 {
  "name": "ovn02_humidity_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "%RH",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-02 humidity max"
 },
 {
  "name": "ovn02_humidity_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-OVN-02 humidity 표본 충족률"
 },
 {
  "name": "ovn02_dust_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "ug/m3",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-02 dust mean"
 },
 {
  "name": "ovn02_dust_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "ug/m3",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-02 dust max"
 },
 {
  "name": "ovn02_dust_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-OVN-02 dust 표본 충족률"
 },
 {
  "name": "ovn02_vibration_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "mm/s",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-02 vibration mean"
 },
 {
  "name": "ovn02_vibration_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "mm/s",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-02 vibration max"
 },
 {
  "name": "ovn02_vibration_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-OVN-02 vibration 표본 충족률"
 },
 {
  "name": "ctg01_temperature_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-CTG-01 temperature mean"
 },
 {
  "name": "ctg01_temperature_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-CTG-01 temperature max"
 },
 {
  "name": "ctg01_temperature_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-CTG-01 temperature 표본 충족률"
 },
 {
  "name": "ctg01_humidity_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "%RH",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-CTG-01 humidity mean"
 },
 {
  "name": "ctg01_humidity_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "%RH",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-CTG-01 humidity max"
 },
 {
  "name": "ctg01_humidity_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-CTG-01 humidity 표본 충족률"
 },
 {
  "name": "ctg01_dust_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "ug/m3",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-CTG-01 dust mean"
 },
 {
  "name": "ctg01_dust_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "ug/m3",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-CTG-01 dust max"
 },
 {
  "name": "ctg01_dust_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-CTG-01 dust 표본 충족률"
 },
 {
  "name": "ctg01_vibration_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "mm/s",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-CTG-01 vibration mean"
 },
 {
  "name": "ctg01_vibration_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "mm/s",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-CTG-01 vibration max"
 },
 {
  "name": "ctg01_vibration_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-CTG-01 vibration 표본 충족률"
 },
 {
  "name": "ins01_temperature_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-INS-01 temperature mean"
 },
 {
  "name": "ins01_temperature_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-INS-01 temperature max"
 },
 {
  "name": "ins01_temperature_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-INS-01 temperature 표본 충족률"
 },
 {
  "name": "ins01_humidity_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "%RH",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-INS-01 humidity mean"
 },
 {
  "name": "ins01_humidity_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "%RH",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-INS-01 humidity max"
 },
 {
  "name": "ins01_humidity_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-INS-01 humidity 표본 충족률"
 },
 {
  "name": "ins01_dust_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "ug/m3",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-INS-01 dust mean"
 },
 {
  "name": "ins01_dust_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "ug/m3",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-INS-01 dust max"
 },
 {
  "name": "ins01_dust_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-INS-01 dust 표본 충족률"
 },
 {
  "name": "ins01_vibration_mean",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "mean",
  "unit": "mm/s",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-INS-01 vibration mean"
 },
 {
  "name": "ins01_vibration_max",
  "dtype": "num",
  "source": "sensor_reading.value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "max",
  "unit": "mm/s",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-INS-01 vibration max"
 },
 {
  "name": "ins01_vibration_fill",
  "dtype": "num",
  "source": "sensor_reading",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-INS-01 vibration 표본 충족률"
 },
 {
  "name": "mix01_mix_speed_mean",
  "dtype": "num",
  "source": "process_param.actual_value/set_value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "avg(actual)",
  "unit": "rpm",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-MIX-01 mix_speed 평균 실측"
 },
 {
  "name": "mix01_mix_speed_std",
  "dtype": "num",
  "source": "process_param.actual_value/set_value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "stddev_samp(actual)",
  "unit": "rpm",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-MIX-01 mix_speed 표준편차"
 },
 {
  "name": "mix01_mix_speed_dev",
  "dtype": "num",
  "source": "process_param.actual_value/set_value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "avg(abs(actual - set))",
  "unit": "rpm",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-MIX-01 mix_speed 설정 대비 평균 절대 편차"
 },
 {
  "name": "mix01_mix_speed_fill",
  "dtype": "num",
  "source": "process_param",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-MIX-01 mix_speed 표본 충족률"
 },
 {
  "name": "prs01_press_pressure_mean",
  "dtype": "num",
  "source": "process_param.actual_value/set_value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "avg(actual)",
  "unit": "MPa",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-PRS-01 press_pressure 평균 실측"
 },
 {
  "name": "prs01_press_pressure_std",
  "dtype": "num",
  "source": "process_param.actual_value/set_value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "stddev_samp(actual)",
  "unit": "MPa",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-PRS-01 press_pressure 표준편차"
 },
 {
  "name": "prs01_press_pressure_dev",
  "dtype": "num",
  "source": "process_param.actual_value/set_value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "avg(abs(actual - set))",
  "unit": "MPa",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-PRS-01 press_pressure 설정 대비 평균 절대 편차"
 },
 {
  "name": "prs01_press_pressure_fill",
  "dtype": "num",
  "source": "process_param",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-PRS-01 press_pressure 표본 충족률"
 },
 {
  "name": "ovn01_oven_temp_mean",
  "dtype": "num",
  "source": "process_param.actual_value/set_value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "avg(actual)",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-01 oven_temp 평균 실측"
 },
 {
  "name": "ovn01_oven_temp_std",
  "dtype": "num",
  "source": "process_param.actual_value/set_value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "stddev_samp(actual)",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-01 oven_temp 표준편차"
 },
 {
  "name": "ovn01_oven_temp_dev",
  "dtype": "num",
  "source": "process_param.actual_value/set_value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "avg(abs(actual - set))",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-01 oven_temp 설정 대비 평균 절대 편차"
 },
 {
  "name": "ovn01_oven_temp_fill",
  "dtype": "num",
  "source": "process_param",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-OVN-01 oven_temp 표본 충족률"
 },
 {
  "name": "ovn02_oven_temp_mean",
  "dtype": "num",
  "source": "process_param.actual_value/set_value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "avg(actual)",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-02 oven_temp 평균 실측"
 },
 {
  "name": "ovn02_oven_temp_std",
  "dtype": "num",
  "source": "process_param.actual_value/set_value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "stddev_samp(actual)",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-02 oven_temp 표준편차"
 },
 {
  "name": "ovn02_oven_temp_dev",
  "dtype": "num",
  "source": "process_param.actual_value/set_value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "avg(abs(actual - set))",
  "unit": "degC",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-OVN-02 oven_temp 설정 대비 평균 절대 편차"
 },
 {
  "name": "ovn02_oven_temp_fill",
  "dtype": "num",
  "source": "process_param",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-OVN-02 oven_temp 표본 충족률"
 },
 {
  "name": "ctg01_coating_speed_mean",
  "dtype": "num",
  "source": "process_param.actual_value/set_value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "avg(actual)",
  "unit": "m/min",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-CTG-01 coating_speed 평균 실측"
 },
 {
  "name": "ctg01_coating_speed_std",
  "dtype": "num",
  "source": "process_param.actual_value/set_value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "stddev_samp(actual)",
  "unit": "m/min",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-CTG-01 coating_speed 표준편차"
 },
 {
  "name": "ctg01_coating_speed_dev",
  "dtype": "num",
  "source": "process_param.actual_value/set_value",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "avg(abs(actual - set))",
  "unit": "m/min",
  "missing": "표본<50% 또는 미방문이면 NULL",
  "description": "EQ-CTG-01 coating_speed 설정 대비 평균 절대 편차"
 },
 {
  "name": "ctg01_coating_speed_fill",
  "dtype": "num",
  "source": "process_param",
  "join_key": "dataset_id+equipment_id",
  "window": "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff",
  "agg": "min(1, n / (구간초/측정주기))",
  "unit": "ratio",
  "missing": "미방문이면 NULL",
  "description": "EQ-CTG-01 coating_speed 표본 충족률"
 },
 {
  "name": "mix01_maint_h",
  "dtype": "num",
  "source": "maintenance_log.ts",
  "join_key": "dataset_id+equipment_id",
  "window": "ts<=cutoff AND recorded_at<=cutoff",
  "agg": "cutoff - max(ts)",
  "unit": "hour",
  "missing": "정비 없으면 NULL",
  "description": "EQ-MIX-01 마지막 정비 후 경과 시간"
 },
 {
  "name": "mix01_alert_n",
  "dtype": "num",
  "source": "alert",
  "join_key": "dataset_id+equipment_id",
  "window": "start_ts<=cutoff AND detected_at<=cutoff, 방문 구간과 겹침",
  "agg": "count",
  "unit": "count",
  "missing": "미방문이면 NULL",
  "description": "EQ-MIX-01 방문 중 Alert 건수"
 },
 {
  "name": "mix01_alert_s",
  "dtype": "num",
  "source": "alert",
  "join_key": "dataset_id+equipment_id",
  "window": "[start_ts, min(end_ts, cutoff)] 와 방문 구간의 겹침",
  "agg": "sum(duration)",
  "unit": "s",
  "missing": "미방문이면 NULL",
  "description": "EQ-MIX-01 방문 중 Alert 지속 시간"
 },
 {
  "name": "prs01_maint_h",
  "dtype": "num",
  "source": "maintenance_log.ts",
  "join_key": "dataset_id+equipment_id",
  "window": "ts<=cutoff AND recorded_at<=cutoff",
  "agg": "cutoff - max(ts)",
  "unit": "hour",
  "missing": "정비 없으면 NULL",
  "description": "EQ-PRS-01 마지막 정비 후 경과 시간"
 },
 {
  "name": "prs01_alert_n",
  "dtype": "num",
  "source": "alert",
  "join_key": "dataset_id+equipment_id",
  "window": "start_ts<=cutoff AND detected_at<=cutoff, 방문 구간과 겹침",
  "agg": "count",
  "unit": "count",
  "missing": "미방문이면 NULL",
  "description": "EQ-PRS-01 방문 중 Alert 건수"
 },
 {
  "name": "prs01_alert_s",
  "dtype": "num",
  "source": "alert",
  "join_key": "dataset_id+equipment_id",
  "window": "[start_ts, min(end_ts, cutoff)] 와 방문 구간의 겹침",
  "agg": "sum(duration)",
  "unit": "s",
  "missing": "미방문이면 NULL",
  "description": "EQ-PRS-01 방문 중 Alert 지속 시간"
 },
 {
  "name": "ovn01_maint_h",
  "dtype": "num",
  "source": "maintenance_log.ts",
  "join_key": "dataset_id+equipment_id",
  "window": "ts<=cutoff AND recorded_at<=cutoff",
  "agg": "cutoff - max(ts)",
  "unit": "hour",
  "missing": "정비 없으면 NULL",
  "description": "EQ-OVN-01 마지막 정비 후 경과 시간"
 },
 {
  "name": "ovn01_alert_n",
  "dtype": "num",
  "source": "alert",
  "join_key": "dataset_id+equipment_id",
  "window": "start_ts<=cutoff AND detected_at<=cutoff, 방문 구간과 겹침",
  "agg": "count",
  "unit": "count",
  "missing": "미방문이면 NULL",
  "description": "EQ-OVN-01 방문 중 Alert 건수"
 },
 {
  "name": "ovn01_alert_s",
  "dtype": "num",
  "source": "alert",
  "join_key": "dataset_id+equipment_id",
  "window": "[start_ts, min(end_ts, cutoff)] 와 방문 구간의 겹침",
  "agg": "sum(duration)",
  "unit": "s",
  "missing": "미방문이면 NULL",
  "description": "EQ-OVN-01 방문 중 Alert 지속 시간"
 },
 {
  "name": "ovn02_maint_h",
  "dtype": "num",
  "source": "maintenance_log.ts",
  "join_key": "dataset_id+equipment_id",
  "window": "ts<=cutoff AND recorded_at<=cutoff",
  "agg": "cutoff - max(ts)",
  "unit": "hour",
  "missing": "정비 없으면 NULL",
  "description": "EQ-OVN-02 마지막 정비 후 경과 시간"
 },
 {
  "name": "ovn02_alert_n",
  "dtype": "num",
  "source": "alert",
  "join_key": "dataset_id+equipment_id",
  "window": "start_ts<=cutoff AND detected_at<=cutoff, 방문 구간과 겹침",
  "agg": "count",
  "unit": "count",
  "missing": "미방문이면 NULL",
  "description": "EQ-OVN-02 방문 중 Alert 건수"
 },
 {
  "name": "ovn02_alert_s",
  "dtype": "num",
  "source": "alert",
  "join_key": "dataset_id+equipment_id",
  "window": "[start_ts, min(end_ts, cutoff)] 와 방문 구간의 겹침",
  "agg": "sum(duration)",
  "unit": "s",
  "missing": "미방문이면 NULL",
  "description": "EQ-OVN-02 방문 중 Alert 지속 시간"
 },
 {
  "name": "ctg01_maint_h",
  "dtype": "num",
  "source": "maintenance_log.ts",
  "join_key": "dataset_id+equipment_id",
  "window": "ts<=cutoff AND recorded_at<=cutoff",
  "agg": "cutoff - max(ts)",
  "unit": "hour",
  "missing": "정비 없으면 NULL",
  "description": "EQ-CTG-01 마지막 정비 후 경과 시간"
 },
 {
  "name": "ctg01_alert_n",
  "dtype": "num",
  "source": "alert",
  "join_key": "dataset_id+equipment_id",
  "window": "start_ts<=cutoff AND detected_at<=cutoff, 방문 구간과 겹침",
  "agg": "count",
  "unit": "count",
  "missing": "미방문이면 NULL",
  "description": "EQ-CTG-01 방문 중 Alert 건수"
 },
 {
  "name": "ctg01_alert_s",
  "dtype": "num",
  "source": "alert",
  "join_key": "dataset_id+equipment_id",
  "window": "[start_ts, min(end_ts, cutoff)] 와 방문 구간의 겹침",
  "agg": "sum(duration)",
  "unit": "s",
  "missing": "미방문이면 NULL",
  "description": "EQ-CTG-01 방문 중 Alert 지속 시간"
 },
 {
  "name": "ins01_maint_h",
  "dtype": "num",
  "source": "maintenance_log.ts",
  "join_key": "dataset_id+equipment_id",
  "window": "ts<=cutoff AND recorded_at<=cutoff",
  "agg": "cutoff - max(ts)",
  "unit": "hour",
  "missing": "정비 없으면 NULL",
  "description": "EQ-INS-01 마지막 정비 후 경과 시간"
 },
 {
  "name": "ins01_alert_n",
  "dtype": "num",
  "source": "alert",
  "join_key": "dataset_id+equipment_id",
  "window": "start_ts<=cutoff AND detected_at<=cutoff, 방문 구간과 겹침",
  "agg": "count",
  "unit": "count",
  "missing": "미방문이면 NULL",
  "description": "EQ-INS-01 방문 중 Alert 건수"
 },
 {
  "name": "ins01_alert_s",
  "dtype": "num",
  "source": "alert",
  "join_key": "dataset_id+equipment_id",
  "window": "[start_ts, min(end_ts, cutoff)] 와 방문 구간의 겹침",
  "agg": "sum(duration)",
  "unit": "s",
  "missing": "미방문이면 NULL",
  "description": "EQ-INS-01 방문 중 Alert 지속 시간"
 }
]
```
