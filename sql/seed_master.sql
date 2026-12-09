-- 마스터 seed (설계서 5장: 마스터는 데이터셋끼리 공유, 처음 seed 후 수정하지 않음)
-- 실행: psql -v ON_ERROR_STOP=1 -U postgres -d pilot -f sql/seed_master.sql  (재실행 안전)
BEGIN;
SET search_path = pilot;

INSERT INTO equipment (equipment_id, line, name) VALUES
    ('EQ-MIX-01', 'L1', '원료 혼합기'),
    ('EQ-PRS-01', 'L1', '성형 프레스'),
    ('EQ-OVN-01', 'L1', '경화로 1호'),
    ('EQ-OVN-02', 'L1', '경화로 2호'),
    ('EQ-CTG-01', 'L1', '표면 코팅기'),
    ('EQ-INS-01', 'L1', '비전 검사 스테이션')
ON CONFLICT DO NOTHING;

INSERT INTO supplier (supplier_id, name) VALUES
    ('SUP-A', '공급업체 A'), ('SUP-B', '공급업체 B'), ('SUP-C', '공급업체 C')
ON CONFLICT DO NOTHING;

-- metric_catalog: 환경(env)과 공정 파라미터(process)를 함께 둔다. sample_period_s는 측정 주기.
INSERT INTO metric_catalog (metric, unit, dtype, min_value, max_value, sample_period_s) VALUES
    ('temperature',    'degC',  'float', -10, 60,   10),
    ('humidity',       '%RH',   'float',   0, 100,  10),
    ('dust',           'ug/m3', 'float',   0, 1000, 30),
    ('vibration',      'mm/s',  'float',   0, 50,    5),
    ('mix_speed',      'rpm',   'float',   0, 3000,  5),
    ('press_pressure', 'MPa',   'float',   0, 50,    5),
    ('oven_temp',      'degC',  'float',   0, 400,   5),
    ('coating_speed',  'm/min', 'float',   0, 30,    5)
ON CONFLICT DO NOTHING;

INSERT INTO route_version (route_version_id, name, reason)
SELECT 'R1', 'L1 직선 경로', '파일럿 초기 경로'
WHERE NOT EXISTS (SELECT 1 FROM route_version WHERE route_version_id = 'R1');

INSERT INTO route_step (route_version_id, step_no, required)
SELECT 'R1', s, true FROM generate_series(1, 5) s
WHERE NOT EXISTS (SELECT 1 FROM route_step WHERE route_version_id = 'R1');

INSERT INTO route_step_equipment (route_version_id, step_no, equipment_id)
SELECT * FROM (VALUES ('R1', 1, 'EQ-MIX-01'), ('R1', 2, 'EQ-PRS-01'), ('R1', 3, 'EQ-OVN-01'),
                      ('R1', 3, 'EQ-OVN-02'), ('R1', 4, 'EQ-CTG-01'), ('R1', 5, 'EQ-INS-01')) v(r, s, e)
WHERE NOT EXISTS (SELECT 1 FROM route_step_equipment WHERE route_version_id = 'R1');

INSERT INTO dataset (dataset_id, kind, params)
VALUES ('LIVE', 'LIVE', '{"note": "실시간 카메라 시연 경로"}')
ON CONFLICT DO NOTHING;

INSERT INTO camera_config (version, device_id, width, height, fps, lighting, latency_ms, created_by, reason)
SELECT 'cam-v1', 'folder:var/camera_feed', 640, 640, 10, '폴더 입력(카메라 미정)', 0, 'system', '초기 설정'
WHERE NOT EXISTS (SELECT 1 FROM camera_config WHERE version = 'cam-v1');

COMMIT;
