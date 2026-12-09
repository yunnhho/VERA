-- pilot_schema_v1_5.sql 제약 검증 테스트. 실패하면 예외로 중단된다.
\set ON_ERROR_STOP 1
SET search_path = pilot;
SET lc_messages = 'C';  -- 오류 메시지 패턴을 서버 로캘과 무관하게 영문으로 맞춘다

\pset tuples_only on
CREATE OR REPLACE FUNCTION pg_temp.expect_error(p_sql text, p_name text, p_pattern text) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    BEGIN
        EXECUTE p_sql;
    EXCEPTION WHEN OTHERS THEN
        IF SQLERRM !~* p_pattern THEN
            RAISE EXCEPTION 'FAIL  % (wrong error: %)', p_name, SQLERRM;
        END IF;
        RAISE NOTICE 'PASS  %', p_name;
        RETURN;
    END;
    RAISE EXCEPTION 'FAIL  % (no error raised)', p_name;
END $$;

-- 기준 데이터
INSERT INTO dataset VALUES ('LIVE', 'LIVE', NULL, NULL, '{}', now()),
                           ('B1', 'B', 42, 'gen-0.1', '{"inject":"humidity"}', now());
INSERT INTO equipment VALUES ('EQ01', 'L1', 'Press'), ('EQ02', 'L1', 'Inspect');
INSERT INTO supplier VALUES ('S1', 'Supplier 1');
INSERT INTO material_lot VALUES ('LOT1', 'LIVE', 'S1', 'A', '{}'), ('LOTB', 'B1', 'S1', 'A', '{}');
INSERT INTO metric_catalog VALUES ('temp', 'C', 'float', -20, 80, 1), ('humidity', '%', 'float', 0, 100, 1);
INSERT INTO route_version VALUES ('R1', 'linear', NULL, now());
INSERT INTO route_step VALUES ('R1', 1, true), ('R1', 2, true);
INSERT INTO route_step_equipment VALUES ('R1', 1, 'EQ01'), ('R1', 2, 'EQ02');
INSERT INTO product VALUES ('P1', 'LIVE', 'R1', 'LOT1', 'L1', 'D', false, now()),
                           ('P2', 'LIVE', 'R1', 'LOT1', 'L1', 'D', false, now());
INSERT INTO model_registry (model_id, model_type, artifact_path, artifact_sha256, class_map, code_commit, env_hash)
VALUES ('rtdetr-1', 'RTDETR', 'm/rtdetr.pt', repeat('a', 64), '{"0":"scratch"}', 'abc', repeat('e', 64));
INSERT INTO model_registry (model_id, model_type, artifact_path, artifact_sha256, input_features, feature_version, code_commit, env_hash)
VALUES ('cb-1', 'CATBOOST', 'm/cb.cbm', repeat('b', 64), '["humidity_mean"]', 'fv1', 'abc', repeat('e', 64));
INSERT INTO threshold_set (version, model_id, created_by, reason) VALUES ('t1', 'rtdetr-1', 'kim', 'init');
INSERT INTO threshold_rule VALUES (1, 'scratch', 0.7, 0.4, 'NORMAL');
INSERT INTO camera_config (version, device_id, width, height, fps, created_by, reason)
VALUES ('c1', 'usb0', 1920, 1080, 30, 'kim', 'init');

-- 1. 임계값 대소 관계
SELECT pg_temp.expect_error($$INSERT INTO threshold_rule VALUES (1, 'dent', 0.3, 0.6, 'NORMAL')$$, 'review_th > ng_th 거부', 'threshold_rule_check');

-- 2. 공정 이력: 제품당 진행 중 1건, 상태와 out_ts 조합
INSERT INTO product_process (product_id, equipment_id, step_no, status, in_ts) VALUES ('P1', 'EQ01', 1, 'IN_PROGRESS', now());
SELECT pg_temp.expect_error($$INSERT INTO product_process (product_id, equipment_id, step_no, status, in_ts) VALUES ('P1', 'EQ02', 2, 'IN_PROGRESS', now())$$, '진행 중 공정 2건 거부', 'uq_process_one_in_progress');
SELECT pg_temp.expect_error($$INSERT INTO product_process (product_id, equipment_id, step_no, status, in_ts) VALUES ('P2', 'EQ01', 1, 'DONE', now())$$, 'DONE인데 out_ts NULL 거부', 'product_process_check');
SELECT pg_temp.expect_error($$INSERT INTO product_process (product_id, equipment_id, step_no, status, in_ts, out_ts) VALUES ('P2', 'EQ01', 1, 'DONE', now(), now() - interval '1 min')$$, 'out_ts < in_ts 거부', 'product_process_check');

-- 3. 복합 FK: 측정값의 dataset이 원본 메시지와 다르면 거부
INSERT INTO mqtt_message VALUES ('00000000-0000-0000-0000-000000000001', 'LIVE', 'MQTT', 'factory/LIVE/L1/EQ01/env',
    '{"metrics":{"temp":24.1}}', repeat('c', 64), now(), now());
INSERT INTO sensor_reading (msg_id, metric, dataset_id, equipment_id, event_ts, received_ts, value)
VALUES ('00000000-0000-0000-0000-000000000001', 'temp', 'LIVE', 'EQ01', now(), now(), 24.1);
SELECT pg_temp.expect_error($$INSERT INTO sensor_reading (msg_id, metric, dataset_id, equipment_id, event_ts, received_ts, value)
    VALUES ('00000000-0000-0000-0000-000000000001', 'humidity', 'B1', 'EQ01', now(), now(), 40)$$, '원본과 dataset 불일치 거부', 'foreign key');
SELECT pg_temp.expect_error($$INSERT INTO sensor_reading (msg_id, metric, dataset_id, equipment_id, event_ts, received_ts, value)
    VALUES ('00000000-0000-0000-0000-000000000001', 'temp', 'LIVE', 'EQ01', now(), now(), 24.1)$$, '같은 msg_id·metric 중복 거부', 'sensor_reading_pkey');

-- 4. append-only
SELECT pg_temp.expect_error($$UPDATE mqtt_message SET topic = 'x'$$, 'mqtt_message UPDATE 거부', 'append-only');
SELECT pg_temp.expect_error($$DELETE FROM model_registry WHERE model_id = 'cb-1'$$, 'model_registry DELETE 거부', 'append-only');

-- 5. Claim과 lease: 이전 Worker의 쓰기 차단
INSERT INTO inspection_job (event_id, product_id, dataset_id, equipment_id, dwell_end_ts)
VALUES ('00000000-0000-0000-0000-0000000000a1', 'P1', 'LIVE', 'EQ02', now() + interval '1 min');
SELECT pg_temp.expect_error($$INSERT INTO inspection_job (event_id, product_id, dataset_id, equipment_id, dwell_end_ts)
    VALUES ('00000000-0000-0000-0000-0000000000a1', 'P1', 'LIVE', 'EQ02', now())$$, '같은 event_id Job 중복 거부', 'event_id_key');

DO $$
DECLARE j1 inspection_job; j2 inspection_job; ok boolean;
BEGIN
    j1 := claim_inspection_job('w1', interval '30 seconds');
    IF j1.attempt_no <> 1 THEN RAISE EXCEPTION 'FAIL claim attempt_no'; END IF;
    -- lease가 살아 있으면 다른 Worker는 가져갈 수 없다
    j2 := claim_inspection_job('w2', interval '30 seconds');
    IF j2.job_id IS NOT NULL THEN RAISE EXCEPTION 'FAIL 살아 있는 lease 재Claim'; END IF;
    -- lease 만료 시뮬레이션
    UPDATE inspection_job SET lease_until = now() - interval '1 second' WHERE job_id = j1.job_id;
    -- 아직 아무도 다시 가져가지 않았어도 이전 Worker 쓰기는 거부
    ok := transition_inspection_job(j1.job_id, j1.attempt_no, 'w1', 'CAPTURING');
    IF ok THEN RAISE EXCEPTION 'FAIL 만료된 lease로 쓰기 성공'; END IF;
    j2 := claim_inspection_job('w2', interval '30 seconds');
    IF j2.attempt_no <> 2 THEN RAISE EXCEPTION 'FAIL 재Claim attempt_no'; END IF;
    ok := transition_inspection_job(j1.job_id, 1, 'w1', 'CAPTURING');
    IF ok THEN RAISE EXCEPTION 'FAIL 이전 attempt_no로 쓰기 성공'; END IF;
    ok := transition_inspection_job(j2.job_id, 2, 'w2', 'CAPTURING');
    IF NOT ok THEN RAISE EXCEPTION 'FAIL 현재 소유자 쓰기 실패'; END IF;
    RAISE NOTICE 'PASS  lease·fencing token';
END $$;

-- 6. 상태별 필수 필드: CAPTURING인데 capture_started_at 없음
SELECT pg_temp.expect_error($$UPDATE inspection_job SET state = 'CAPTURING', capture_started_at = NULL$$, 'CAPTURING 필수 시각 누락 거부', 'inspection_job_check');

-- 7. 재시도 한도: 4번째 실패는 FAILED_FINAL로 전환
DO $$
DECLARE j inspection_job; i int;
BEGIN
    UPDATE inspection_job SET capture_started_at = now() WHERE capture_started_at IS NULL;
    FOR i IN 1..4 LOOP
        UPDATE inspection_job SET lease_until = now() - interval '1 second';
        j := claim_inspection_job('w3', interval '30 seconds');
        PERFORM transition_inspection_job(j.job_id, j.attempt_no, 'w3', 'FAILED_RETRYABLE', 'CAM_TIMEOUT');
    END LOOP;
    SELECT * INTO j FROM inspection_job LIMIT 1;
    IF j.state <> 'FAILED_FINAL' OR j.retry_count <> 3 THEN
        RAISE EXCEPTION 'FAIL 재시도 한도 state=% retry=%', j.state, j.retry_count;
    END IF;
    IF (SELECT count(*) FROM inspection_job_event WHERE job_id = j.job_id) < 9 THEN
        RAISE EXCEPTION 'FAIL 상태 전이 이력 누락';
    END IF;
    RAISE NOTICE 'PASS  재시도 한도와 전이 이력';
END $$;

-- 8. 판정 규칙
INSERT INTO inspection_job (event_id, product_id, dataset_id, equipment_id, state, attempt_no, dwell_end_ts,
                            capture_started_at, frame_acquired_at, image_path, image_sha256)
VALUES ('00000000-0000-0000-0000-0000000000a2', 'P2', 'LIVE', 'EQ02', 'DONE', 1, now(), now(), now(), 'img/2_1.png', repeat('d', 64));

-- AI REVIEW는 최종이 아님
SELECT pg_temp.expect_error($$INSERT INTO inspection (product_id, dataset_id, method, result, is_final, job_id, image_path, image_sha256,
    model_id, threshold_set_id, camera_config_id, captured_at, inferred_at)
    VALUES ('P2', 'LIVE', 'AI', 'REVIEW', true, (SELECT job_id FROM inspection_job WHERE product_id = 'P2'), 'img/2_1.png', repeat('d', 64), 'rtdetr-1', 1, 1, now(), now())$$, 'AI REVIEW를 최종으로 지정 거부', 'inspection_check');
INSERT INTO inspection (product_id, dataset_id, method, result, is_final, job_id, image_path, image_sha256,
    model_id, threshold_set_id, camera_config_id, captured_at, inferred_at)
VALUES ('P2', 'LIVE', 'AI', 'REVIEW', false, (SELECT job_id FROM inspection_job WHERE product_id = 'P2'), 'img/2_1.png', repeat('d', 64), 'rtdetr-1', 1, 1, now(), now());

-- 다른 제품의 판정을 prev로 지정하면 거부
SELECT pg_temp.expect_error($$INSERT INTO inspection (product_id, dataset_id, method, result, is_final, operator, reason, prev_inspection_id)
    VALUES ('P1', 'LIVE', 'MANUAL', 'OK', true, 'kim', 'check', (SELECT inspection_id FROM inspection WHERE product_id = 'P2' AND method = 'AI'))$$, '다른 제품의 prev 거부', 'must be an AI REVIEW');
SELECT pg_temp.expect_error($$INSERT INTO inspection (product_id, dataset_id, method, result, is_final, operator, prev_inspection_id)
    VALUES ('P2', 'LIVE', 'MANUAL', 'OK', true, 'kim', (SELECT inspection_id FROM inspection WHERE product_id = 'P2' AND method = 'AI'))$$, 'MANUAL 사유 누락 거부', 'inspection_check');
INSERT INTO inspection (product_id, dataset_id, method, result, is_final, operator, reason, prev_inspection_id)
VALUES ('P2', 'LIVE', 'MANUAL', 'NG', true, 'kim', '스크래치 확인', (SELECT inspection_id FROM inspection WHERE product_id = 'P2' AND method = 'AI'));
SELECT pg_temp.expect_error($$INSERT INTO inspection (product_id, dataset_id, method, result, is_final, operator, reason, prev_inspection_id)
    VALUES ('P2', 'LIVE', 'MANUAL', 'OK', true, 'lee', '재확인', (SELECT inspection_id FROM inspection WHERE product_id = 'P2' AND method = 'AI'))$$, '제품당 최종 판정 2건 거부', 'uq_inspection_final|must be an AI REVIEW');

-- 9. 학습 라벨 뷰와 이미지 무결성
DO $$ BEGIN
    IF (SELECT count(*) FROM v_training_label WHERE product_id = 'P2' AND label = 'NG') <> 1 THEN
        RAISE EXCEPTION 'FAIL v_training_label'; END IF;
    INSERT INTO image_check (inspection_id, status) VALUES ((SELECT inspection_id FROM inspection WHERE product_id = 'P2' AND method = 'AI'), 'MISSING');
    IF (SELECT count(*) FROM v_training_label WHERE product_id = 'P2') <> 0 THEN
        RAISE EXCEPTION 'FAIL MISSING 이미지가 학습 대상에 남음'; END IF;
    RAISE NOTICE 'PASS  학습 라벨 뷰와 image_check';
END $$;

-- 10. 모델 평가: test는 모델당 1건
INSERT INTO model_evaluation (model_id, split, metrics) VALUES ('cb-1', 'test', '{"pr_auc":0.8}');
SELECT pg_temp.expect_error($$INSERT INTO model_evaluation (model_id, split, metrics) VALUES ('cb-1', 'test', '{}')$$, 'test 평가 2건 거부', 'uq_model_eval_test_once');

-- 11. prediction의 feature_version 일치
INSERT INTO job_run (run_id, job_name, state, created_at, started_at, finished_at)
VALUES ('00000000-0000-0000-0000-0000000000f1', 'batch', 'SUCCEEDED', now(), now(), now());
INSERT INTO feature_snapshot (product_id, feature_version, cutoff_ts, features) VALUES ('P2', 'fv1', now(), '{}'),
                                                                                       ('P1', 'fv2', now(), '{}');
INSERT INTO prediction (model_id, snapshot_id, job_run_id, score, shap_top) VALUES ('cb-1', (SELECT snapshot_id FROM feature_snapshot WHERE feature_version = 'fv1'), '00000000-0000-0000-0000-0000000000f1', 0.3, '[]');
SELECT pg_temp.expect_error($$INSERT INTO prediction (model_id, snapshot_id, job_run_id, score, shap_top)
    VALUES ('cb-1', (SELECT snapshot_id FROM feature_snapshot WHERE feature_version = 'fv2'), '00000000-0000-0000-0000-0000000000f1', 0.3, '[]')$$, 'feature_version 불일치 거부', 'feature_version mismatch');
SELECT pg_temp.expect_error($$INSERT INTO feature_snapshot (product_id, feature_version, cutoff_ts, features) VALUES ('P3', 'fv1', NULL, '{}')$$, 'cutoff NULL 거부', 'not-null|null value');

-- 12. 앱 계정 권한
SET ROLE pilot_app;
SELECT pg_temp.expect_error($$UPDATE inspection SET reason = 'x'$$, 'pilot_app의 inspection UPDATE 거부', 'permission denied');
SELECT pg_temp.expect_error($$DELETE FROM sensor_reading$$, 'pilot_app의 sensor_reading DELETE 거부', 'permission denied');
UPDATE alert SET end_ts = now() WHERE false;   -- 허용된 UPDATE는 통과해야 함
RESET ROLE;

\echo ALL TESTS PASSED
