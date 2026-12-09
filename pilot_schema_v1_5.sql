-- 비전 AI + 환경 판정 파일럿 DDL 초안 (설계서 v1.5 기준)
-- 대상: PostgreSQL 16. 모든 시각은 timestamptz(UTC 저장).
-- 실행: psql -v ON_ERROR_STOP=1 -f pilot_schema_v1_5.sql

BEGIN;

DROP SCHEMA IF EXISTS pilot CASCADE;
CREATE SCHEMA pilot;
SET search_path = pilot;

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pilot_app') THEN
        CREATE ROLE pilot_app LOGIN;  -- 비밀번호는 배포 시 환경 변수로 주입: ALTER ROLE pilot_app PASSWORD :'app_pw'
    END IF;
END $$;

-- 추가만 가능한 테이블에 거는 공통 trigger (권한 회수와 이중 방어)
CREATE FUNCTION forbid_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'append-only table %: % is not allowed', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'insufficient_privilege';
END $$;

-- =========================================================
-- 1. 관리·마스터
-- =========================================================
CREATE TABLE dataset (
    dataset_id        text PRIMARY KEY,
    kind              text NOT NULL CHECK (kind IN ('LIVE', 'A', 'B', 'B_SHUFFLE')),
    seed              bigint,
    generator_version text,
    params            jsonb NOT NULL DEFAULT '{}',   -- 생성 규칙, 주입 변수·강도, 수신 지연 분포
    created_at        timestamptz NOT NULL DEFAULT now(),
    CHECK (kind = 'LIVE' OR (seed IS NOT NULL AND generator_version IS NOT NULL))
);

CREATE TABLE equipment (
    equipment_id text PRIMARY KEY,
    line         text NOT NULL,
    name         text NOT NULL
);

CREATE TABLE supplier (
    supplier_id text PRIMARY KEY,
    name        text NOT NULL
);

CREATE TABLE material_lot (
    lot_id      text PRIMARY KEY,
    dataset_id  text NOT NULL REFERENCES dataset,
    supplier_id text NOT NULL REFERENCES supplier,
    grade       text,
    params      jsonb NOT NULL DEFAULT '{}',
    UNIQUE (lot_id, dataset_id)
);

CREATE TABLE metric_catalog (
    metric          text PRIMARY KEY,
    unit            text NOT NULL,
    dtype           text NOT NULL CHECK (dtype IN ('float', 'int', 'bool')),
    min_value       double precision,
    max_value       double precision,
    sample_period_s numeric NOT NULL CHECK (sample_period_s > 0),
    CHECK (min_value IS NULL OR max_value IS NULL OR min_value <= max_value)
);

CREATE TABLE route_version (
    route_version_id text PRIMARY KEY,
    name             text NOT NULL,
    reason           text,
    created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE route_step (
    route_version_id text NOT NULL REFERENCES route_version,
    step_no          int  NOT NULL CHECK (step_no > 0),
    required         boolean NOT NULL DEFAULT true,
    PRIMARY KEY (route_version_id, step_no)
);

CREATE TABLE route_step_equipment (
    route_version_id text NOT NULL,
    step_no          int  NOT NULL,
    equipment_id     text NOT NULL REFERENCES equipment,
    PRIMARY KEY (route_version_id, step_no, equipment_id),
    FOREIGN KEY (route_version_id, step_no) REFERENCES route_step
);

CREATE TABLE job_run (
    run_id       uuid PRIMARY KEY,
    job_name     text NOT NULL,
    state        text NOT NULL CHECK (state IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'STALE')),
    attempt_no   int  NOT NULL DEFAULT 0,
    locked_by    text,
    lease_until  timestamptz,
    heartbeat_at timestamptz,
    params       jsonb NOT NULL DEFAULT '{}',
    error        text,
    created_at   timestamptz NOT NULL DEFAULT now(),
    started_at   timestamptz,
    finished_at  timestamptz,
    CHECK (state <> 'RUNNING' OR (locked_by IS NOT NULL AND lease_until IS NOT NULL AND started_at IS NOT NULL)),
    CHECK (state NOT IN ('SUCCEEDED', 'FAILED') OR finished_at IS NOT NULL)
);
CREATE UNIQUE INDEX uq_job_run_one_running ON job_run (job_name) WHERE state = 'RUNNING';

CREATE TABLE process_heartbeat (
    process_name text PRIMARY KEY,
    pid          int  NOT NULL,
    status       text NOT NULL CHECK (status IN ('STARTING', 'READY', 'STOPPING')),
    started_at   timestamptz NOT NULL,
    heartbeat_at timestamptz NOT NULL
);

CREATE TABLE backup_log (
    backup_id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    started_at      timestamptz NOT NULL,
    finished_at     timestamptz NOT NULL,
    status          text NOT NULL CHECK (status IN ('COMPLETE', 'FAILED')),
    attempt         int  NOT NULL CHECK (attempt BETWEEN 1 AND 3),
    targets         jsonb NOT NULL,
    manifest_path   text,
    manifest_sha256 char(64),
    total_bytes     bigint,
    error           text,
    CHECK (status <> 'COMPLETE' OR (manifest_path IS NOT NULL AND manifest_sha256 IS NOT NULL)),
    CHECK (finished_at >= started_at)
);

-- =========================================================
-- 2. 모델·설정 (등록 후 불변)
-- =========================================================
CREATE TABLE annotation_version (
    annotation_version_id text PRIMARY KEY,
    tool                  text NOT NULL CHECK (tool IN ('LABEL_STUDIO', 'CVAT')),
    export_path           text NOT NULL,
    export_sha256         char(64) NOT NULL,
    approved              boolean NOT NULL DEFAULT false,
    approved_by           text,
    created_at            timestamptz NOT NULL DEFAULT now(),
    CHECK (NOT approved OR approved_by IS NOT NULL)
);

CREATE TABLE split_manifest (
    split_manifest_id     text PRIMARY KEY,
    kind                  text NOT NULL CHECK (kind IN ('VISION', 'TABULAR')),
    dataset_id            text REFERENCES dataset,
    annotation_version_id text REFERENCES annotation_version,
    manifest              jsonb NOT NULL,     -- train/val/test 별 sample_id 또는 lot_id 목록
    manifest_sha256       char(64) NOT NULL,
    created_at            timestamptz NOT NULL DEFAULT now(),
    CHECK ((kind = 'VISION' AND annotation_version_id IS NOT NULL)
        OR (kind = 'TABULAR' AND dataset_id IS NOT NULL))
);

CREATE TABLE model_registry (
    model_id          text PRIMARY KEY,
    model_type        text NOT NULL CHECK (model_type IN ('RTDETR', 'DFINE', 'YOLOX', 'CATBOOST', 'IFOREST')),
    artifact_path     text NOT NULL,
    artifact_sha256   char(64) NOT NULL,
    class_map         jsonb,       -- 비전 모델 필수
    preprocess        jsonb,
    input_features    jsonb,       -- 표 모델 필수: 순서·타입·결측 처리
    feature_version   text,
    params            jsonb NOT NULL DEFAULT '{}',
    train_dataset_id  text REFERENCES dataset,
    split_manifest_id text REFERENCES split_manifest,
    code_commit       text NOT NULL,
    env_hash          char(64) NOT NULL,
    job_run_id        uuid REFERENCES job_run,
    created_at        timestamptz NOT NULL DEFAULT now(),
    CHECK (model_type NOT IN ('RTDETR', 'DFINE', 'YOLOX') OR class_map IS NOT NULL),
    CHECK (model_type NOT IN ('CATBOOST', 'IFOREST') OR (input_features IS NOT NULL AND feature_version IS NOT NULL))
);

CREATE TABLE model_evaluation (
    eval_id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model_id     text NOT NULL REFERENCES model_registry,
    split        text NOT NULL CHECK (split IN ('train', 'val', 'test')),
    metrics      jsonb NOT NULL,
    threshold    numeric,
    job_run_id   uuid REFERENCES job_run,
    evaluated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_model_eval_test_once ON model_evaluation (model_id) WHERE split = 'test';

CREATE TABLE threshold_set (
    threshold_set_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version          text NOT NULL UNIQUE,
    model_id         text NOT NULL REFERENCES model_registry,
    valid_from       timestamptz NOT NULL DEFAULT now(),
    created_by       text NOT NULL,
    reason           text NOT NULL
);

CREATE TABLE threshold_rule (
    threshold_set_id bigint NOT NULL REFERENCES threshold_set,
    class_name       text   NOT NULL,
    ng_th            numeric NOT NULL,
    review_th        numeric NOT NULL,
    severity         text NOT NULL CHECK (severity IN ('NORMAL', 'CRITICAL')),
    PRIMARY KEY (threshold_set_id, class_name),
    CHECK (0 <= review_th AND review_th <= ng_th AND ng_th <= 1)
);

CREATE TABLE camera_config (
    camera_config_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version          text NOT NULL UNIQUE,
    device_id        text NOT NULL,
    width            int  NOT NULL CHECK (width > 0),
    height           int  NOT NULL CHECK (height > 0),
    fps              numeric NOT NULL CHECK (fps > 0),
    exposure         numeric,
    focus            numeric,
    lighting         text,
    roi              jsonb,
    latency_ms       int NOT NULL DEFAULT 0 CHECK (latency_ms >= 0),
    valid_from       timestamptz NOT NULL DEFAULT now(),
    created_by       text NOT NULL,
    reason           text NOT NULL
);

-- =========================================================
-- 3. 생산 컨텍스트·이벤트
-- =========================================================
CREATE TABLE product (
    product_id       text PRIMARY KEY,
    dataset_id       text NOT NULL REFERENCES dataset,
    route_version_id text NOT NULL REFERENCES route_version,
    lot_id           text NOT NULL,
    line             text NOT NULL,
    shift            text NOT NULL,
    route_violation  boolean NOT NULL DEFAULT false,
    created_at       timestamptz NOT NULL,
    UNIQUE (product_id, dataset_id),
    FOREIGN KEY (lot_id, dataset_id) REFERENCES material_lot (lot_id, dataset_id)
);

CREATE TABLE product_process (
    process_instance_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_id   text NOT NULL REFERENCES product,
    equipment_id text NOT NULL REFERENCES equipment,
    step_no      int  NOT NULL CHECK (step_no > 0),
    visit_seq    int  NOT NULL DEFAULT 1 CHECK (visit_seq > 0),
    status       text NOT NULL CHECK (status IN ('IN_PROGRESS', 'DONE')),
    in_ts        timestamptz NOT NULL,
    out_ts       timestamptz,
    resume_count int NOT NULL DEFAULT 0 CHECK (resume_count >= 0),
    UNIQUE (product_id, step_no, visit_seq),
    CHECK ((status = 'IN_PROGRESS' AND out_ts IS NULL)
        OR (status = 'DONE' AND out_ts IS NOT NULL AND out_ts >= in_ts))
);
CREATE UNIQUE INDEX uq_process_one_in_progress ON product_process (product_id) WHERE status = 'IN_PROGRESS';
CREATE INDEX ix_process_equipment_time ON product_process (equipment_id, in_ts);

CREATE TABLE outbox_event (
    event_id         uuid PRIMARY KEY,
    aggregate_id     text NOT NULL,          -- product_id
    dataset_id       text NOT NULL REFERENCES dataset,
    event_type       text NOT NULL CHECK (event_type IN ('created', 'step_in', 'step_out', 'inspect_arrived')),
    topic            text NOT NULL,
    payload          jsonb NOT NULL,
    created_at       timestamptz NOT NULL DEFAULT now(),
    published_at     timestamptz,
    publish_attempts int NOT NULL DEFAULT 0,
    last_error       text,
    CHECK (event_type <> 'inspect_arrived'
        OR (payload ? 'dwell_end_ts' AND payload ? 'equipment_id'))
);
CREATE INDEX ix_outbox_unpublished ON outbox_event (created_at) WHERE published_at IS NULL;

-- =========================================================
-- 4. 원본 메시지·시계열
-- =========================================================
CREATE TABLE mqtt_message (
    msg_id       uuid PRIMARY KEY,
    dataset_id   text NOT NULL REFERENCES dataset,
    source       text NOT NULL CHECK (source IN ('MQTT', 'BULK')),
    topic        text NOT NULL,
    payload      jsonb NOT NULL,
    payload_hash char(64) NOT NULL,
    event_ts     timestamptz NOT NULL,
    received_ts  timestamptz NOT NULL,
    UNIQUE (msg_id, dataset_id)              -- 복합 FK의 참조 대상
);

CREATE TABLE mqtt_message_conflict (
    conflict_id  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    msg_id       uuid NOT NULL REFERENCES mqtt_message,
    topic        text NOT NULL,
    payload      jsonb NOT NULL,
    payload_hash char(64) NOT NULL,
    received_ts  timestamptz NOT NULL
);

CREATE TABLE message_quarantine (
    quarantine_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    topic         text NOT NULL,
    payload       jsonb,
    raw_payload   bytea,                     -- JSON 파싱 실패 시 원문
    reason        text NOT NULL CHECK (reason IN ('CLOCK_SKEW', 'SCHEMA_INVALID', 'DATASET_MISMATCH', 'UNKNOWN_METRIC')),
    received_ts   timestamptz NOT NULL,
    CHECK (payload IS NOT NULL OR raw_payload IS NOT NULL)
);

CREATE TABLE message_review (
    review_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    target_type text NOT NULL CHECK (target_type IN ('CONFLICT', 'QUARANTINE')),
    target_id   bigint NOT NULL,
    reviewed_by text NOT NULL,
    action      text NOT NULL,
    note        text,
    reviewed_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (target_type, target_id)
);

CREATE TABLE sensor_reading (
    msg_id       uuid NOT NULL,
    metric       text NOT NULL REFERENCES metric_catalog,
    dataset_id   text NOT NULL,
    equipment_id text NOT NULL REFERENCES equipment,
    event_ts     timestamptz NOT NULL,
    received_ts  timestamptz NOT NULL,
    value        double precision,
    quality_flag text NOT NULL DEFAULT 'OK' CHECK (quality_flag IN ('OK', 'OUT_OF_RANGE')),
    PRIMARY KEY (msg_id, metric),
    FOREIGN KEY (msg_id, dataset_id) REFERENCES mqtt_message (msg_id, dataset_id)
);
CREATE INDEX ix_sensor_lookup ON sensor_reading (dataset_id, equipment_id, event_ts);

CREATE TABLE process_param (
    msg_id       uuid NOT NULL,
    param        text NOT NULL REFERENCES metric_catalog,
    dataset_id   text NOT NULL,
    equipment_id text NOT NULL REFERENCES equipment,
    event_ts     timestamptz NOT NULL,
    received_ts  timestamptz NOT NULL,
    set_value    double precision,
    actual_value double precision,
    quality_flag text NOT NULL DEFAULT 'OK' CHECK (quality_flag IN ('OK', 'OUT_OF_RANGE')),
    PRIMARY KEY (msg_id, param),
    FOREIGN KEY (msg_id, dataset_id) REFERENCES mqtt_message (msg_id, dataset_id)
);
CREATE INDEX ix_param_lookup ON process_param (dataset_id, equipment_id, event_ts);

CREATE TABLE maintenance_log (
    maintenance_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_id     text NOT NULL REFERENCES dataset,
    equipment_id   text NOT NULL REFERENCES equipment,
    ts             timestamptz NOT NULL,
    recorded_at    timestamptz NOT NULL,
    type           text NOT NULL,
    CHECK (recorded_at >= ts)
);
CREATE INDEX ix_maint_lookup ON maintenance_log (dataset_id, equipment_id, ts);

CREATE TABLE alert (
    alert_id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_id   text NOT NULL REFERENCES dataset,
    equipment_id text NOT NULL REFERENCES equipment,
    metric       text NOT NULL REFERENCES metric_catalog,
    rule         text NOT NULL,
    rule_version text NOT NULL,
    start_ts     timestamptz NOT NULL,
    end_ts       timestamptz,                -- NULL = 진행 중
    detected_at  timestamptz NOT NULL,
    CHECK (end_ts IS NULL OR end_ts >= start_ts),
    CHECK (detected_at >= start_ts)
);
CREATE INDEX ix_alert_lookup ON alert (dataset_id, equipment_id, start_ts);

-- =========================================================
-- 5. 검사 작업·판정
-- =========================================================
CREATE TABLE inspection_job (
    job_id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id           uuid NOT NULL UNIQUE,
    product_id         text NOT NULL,
    dataset_id         text NOT NULL,
    equipment_id       text NOT NULL REFERENCES equipment,
    state              text NOT NULL DEFAULT 'RECEIVED' CHECK (state IN (
                           'RECEIVED', 'CAPTURING', 'CAPTURED', 'STORED', 'INFERRED', 'DONE',
                           'FAILED_RETRYABLE', 'FAILED_FINAL', 'MISSED')),
    error_code         text CHECK (error_code IN (
                           'CAM_TIMEOUT', 'CAM_DISCONNECTED', 'EMPTY_FRAME', 'CORRUPT_IMAGE',
                           'IMAGE_INVALID', 'STORAGE_FAILED', 'INFERENCE_FAILED', 'DWELL_EXPIRED')),
    attempt_no         int NOT NULL DEFAULT 0 CHECK (attempt_no >= 0),     -- Claim마다 +1 (fencing token)
    retry_count        int NOT NULL DEFAULT 0 CHECK (retry_count BETWEEN 0 AND 3),  -- 실패마다 +1
    locked_by          text,
    lease_until        timestamptz,
    dwell_end_ts       timestamptz NOT NULL,
    capture_started_at timestamptz,
    frame_acquired_at  timestamptz,
    image_path         text,
    image_sha256       char(64),
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (product_id, dataset_id) REFERENCES product (product_id, dataset_id),
    CHECK (state NOT IN ('CAPTURING', 'CAPTURED', 'STORED', 'INFERRED', 'DONE') OR capture_started_at IS NOT NULL),
    CHECK (state NOT IN ('CAPTURED', 'STORED', 'INFERRED', 'DONE') OR frame_acquired_at IS NOT NULL),
    CHECK (state NOT IN ('STORED', 'INFERRED', 'DONE') OR (image_path IS NOT NULL AND image_sha256 IS NOT NULL)),
    CHECK (state NOT IN ('FAILED_RETRYABLE', 'FAILED_FINAL') OR error_code IS NOT NULL),
    CHECK (frame_acquired_at IS NULL OR frame_acquired_at >= capture_started_at)
);
CREATE INDEX ix_job_claimable ON inspection_job (created_at)
    WHERE state IN ('RECEIVED', 'CAPTURING', 'CAPTURED', 'STORED', 'INFERRED', 'FAILED_RETRYABLE');

CREATE TABLE inspection_job_event (
    event_seq   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id      bigint NOT NULL REFERENCES inspection_job,
    from_state  text,
    to_state    text NOT NULL,
    attempt_no  int  NOT NULL,
    error_code  text,
    actor       text NOT NULL DEFAULT 'SYSTEM',
    occurred_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE inspection (
    inspection_id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_id         text NOT NULL,
    dataset_id         text NOT NULL,
    method             text NOT NULL CHECK (method IN ('AI', 'MANUAL')),
    result             text NOT NULL CHECK (result IN ('OK', 'NG', 'REVIEW')),
    is_final           boolean NOT NULL,
    -- AI 전용
    job_id             bigint REFERENCES inspection_job,
    image_path         text,
    image_sha256       char(64),
    image_size         bigint,
    brightness         double precision,
    blur_score         double precision,
    model_id           text REFERENCES model_registry,
    threshold_set_id   bigint REFERENCES threshold_set,
    camera_config_id   bigint REFERENCES camera_config,
    captured_at        timestamptz,
    inferred_at        timestamptz,
    -- MANUAL 전용
    operator           text,
    reason             text,
    prev_inspection_id bigint REFERENCES inspection,
    decided_at         timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (product_id, dataset_id) REFERENCES product (product_id, dataset_id),
    CHECK (NOT is_final OR result IN ('OK', 'NG')),
    CHECK (method <> 'AI' OR (
        job_id IS NOT NULL AND image_path IS NOT NULL AND image_sha256 IS NOT NULL
        AND model_id IS NOT NULL AND threshold_set_id IS NOT NULL AND camera_config_id IS NOT NULL
        AND captured_at IS NOT NULL AND inferred_at IS NOT NULL
        AND operator IS NULL AND prev_inspection_id IS NULL
        AND is_final = (result IN ('OK', 'NG')))),        -- AI의 OK/NG는 즉시 최종, REVIEW는 최종 아님
    CHECK (method <> 'MANUAL' OR (
        operator IS NOT NULL AND reason IS NOT NULL AND prev_inspection_id IS NOT NULL
        AND job_id IS NULL AND result IN ('OK', 'NG') AND is_final))
);
CREATE UNIQUE INDEX uq_inspection_final ON inspection (product_id) WHERE is_final;
CREATE UNIQUE INDEX uq_inspection_ai_per_job ON inspection (job_id) WHERE method = 'AI';

CREATE TABLE defect (
    defect_id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    inspection_id bigint NOT NULL REFERENCES inspection,
    class_name    text NOT NULL,
    x1 real NOT NULL, y1 real NOT NULL, x2 real NOT NULL, y2 real NOT NULL,
    score         real NOT NULL CHECK (score BETWEEN 0 AND 1),
    decision      text NOT NULL CHECK (decision IN ('NG', 'REVIEW', 'IGNORED')),
    CHECK (x2 > x1 AND y2 > y1)
);

CREATE TABLE image_check (
    check_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    inspection_id   bigint NOT NULL REFERENCES inspection,
    status          text NOT NULL CHECK (status IN ('OK', 'MISSING', 'CORRUPT')),
    observed_sha256 char(64),
    job_run_id      uuid REFERENCES job_run,
    checked_at      timestamptz NOT NULL DEFAULT now(),
    CHECK (status = 'MISSING' OR observed_sha256 IS NOT NULL)
);
CREATE INDEX ix_image_check_latest ON image_check (inspection_id, checked_at DESC);

-- 비전 학습 데이터 계보
CREATE TABLE vision_sample (
    sample_id   text PRIMARY KEY,
    description text,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE vision_image (
    image_id        text PRIMARY KEY,
    sample_id       text NOT NULL REFERENCES vision_sample,
    session_id      text NOT NULL,
    angle           text,
    file_path       text NOT NULL,
    sha256          char(64) NOT NULL,
    source_image_id text REFERENCES vision_image,     -- 증강본이면 원본
    created_at      timestamptz NOT NULL DEFAULT now()
);

-- =========================================================
-- 6. 분석·리포트
-- =========================================================
CREATE TABLE product_alert (
    product_id   text   NOT NULL REFERENCES product,
    alert_id     bigint NOT NULL REFERENCES alert,
    rule_version text   NOT NULL,
    tagged_at    timestamptz NOT NULL DEFAULT now(),
    job_run_id   uuid REFERENCES job_run,
    PRIMARY KEY (product_id, alert_id)
);

CREATE TABLE feature_snapshot (
    snapshot_id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_id      text NOT NULL REFERENCES product,
    feature_version text NOT NULL,
    cutoff_ts       timestamptz NOT NULL,
    features        jsonb NOT NULL,
    job_run_id      uuid REFERENCES job_run,
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (product_id, feature_version)
);

CREATE TABLE prediction (
    prediction_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model_id      text   NOT NULL REFERENCES model_registry,
    snapshot_id   bigint NOT NULL REFERENCES feature_snapshot,
    job_run_id    uuid   NOT NULL REFERENCES job_run,
    score         double precision NOT NULL CHECK (score BETWEEN 0 AND 1),
    shap_top      jsonb NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (model_id, snapshot_id, job_run_id)
);

CREATE TABLE report (
    report_id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_run_id        uuid NOT NULL REFERENCES job_run,
    dataset_id        text NOT NULL REFERENCES dataset,
    period_start      timestamptz NOT NULL,
    period_end        timestamptz NOT NULL,
    model_id          text NOT NULL REFERENCES model_registry,
    input_hash        char(64) NOT NULL,
    prompt_version    text NOT NULL,
    llm_model         text NOT NULL,          -- 모델명:양자화 (예: qwen3:4b-q4_K_M)
    raw_response      text,
    validation_errors jsonb NOT NULL DEFAULT '[]',
    fallback_used     boolean NOT NULL,
    body              text NOT NULL,
    created_at        timestamptz NOT NULL DEFAULT now(),
    CHECK (period_end >= period_start),
    CHECK (fallback_used OR raw_response IS NOT NULL)
);

CREATE TABLE report_review (
    review_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    report_id   bigint NOT NULL REFERENCES report,
    reviewer    text NOT NULL,
    verdict     text NOT NULL CHECK (verdict IN ('PASS', 'FAIL')),
    rubric      jsonb NOT NULL,               -- 데이터 일치, 인과 단정 없음, 근거 참조
    reviewed_at timestamptz NOT NULL DEFAULT now()
);

-- =========================================================
-- 7. 무결성 trigger
-- =========================================================

-- MANUAL 판정의 prev_inspection_id는 같은 제품의 AI REVIEW 행이어야 한다
CREATE FUNCTION check_manual_prev() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE p inspection%ROWTYPE;
BEGIN
    IF NEW.method <> 'MANUAL' THEN RETURN NEW; END IF;
    SELECT * INTO p FROM inspection WHERE inspection_id = NEW.prev_inspection_id;
    IF p.product_id IS DISTINCT FROM NEW.product_id OR p.method <> 'AI' OR p.result <> 'REVIEW' THEN
        RAISE EXCEPTION 'prev_inspection_id % must be an AI REVIEW of product %',
            NEW.prev_inspection_id, NEW.product_id USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_inspection_manual_prev BEFORE INSERT ON inspection
    FOR EACH ROW EXECUTE FUNCTION check_manual_prev();

-- prediction의 모델과 snapshot은 feature_version이 같아야 한다
CREATE FUNCTION check_prediction_feature_version() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (SELECT feature_version FROM model_registry WHERE model_id = NEW.model_id)
       IS DISTINCT FROM
       (SELECT feature_version FROM feature_snapshot WHERE snapshot_id = NEW.snapshot_id) THEN
        RAISE EXCEPTION 'feature_version mismatch between model % and snapshot %',
            NEW.model_id, NEW.snapshot_id USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_prediction_feature_version BEFORE INSERT ON prediction
    FOR EACH ROW EXECUTE FUNCTION check_prediction_feature_version();

-- 추가만 가능한 테이블
DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'route_version', 'route_step', 'route_step_equipment', 'annotation_version', 'split_manifest',
        'model_registry', 'model_evaluation', 'threshold_set', 'threshold_rule', 'camera_config',
        'mqtt_message', 'mqtt_message_conflict', 'message_quarantine', 'message_review',
        'inspection_job_event', 'inspection', 'defect', 'image_check', 'vision_sample', 'vision_image',
        'feature_snapshot', 'prediction', 'report', 'report_review', 'backup_log']
    LOOP
        EXECUTE format('CREATE TRIGGER trg_%s_append_only BEFORE UPDATE OR DELETE ON %I
                        FOR EACH ROW EXECUTE FUNCTION forbid_mutation()', t, t);
    END LOOP;
END $$;

-- =========================================================
-- 8. 검사 Job 처리 함수 (Claim / 상태 전이)
-- =========================================================

-- 원자적 Claim: 처리 가능한 Job 1건을 잠그고 attempt_no를 올려 소유권을 준다
CREATE FUNCTION claim_inspection_job(p_worker text, p_lease interval)
RETURNS inspection_job LANGUAGE plpgsql AS $$
DECLARE j inspection_job;
BEGIN
    SELECT * INTO j FROM inspection_job
    WHERE state IN ('RECEIVED', 'CAPTURING', 'CAPTURED', 'STORED', 'INFERRED', 'FAILED_RETRYABLE')
      AND (lease_until IS NULL OR lease_until < now())
    ORDER BY created_at
    FOR UPDATE SKIP LOCKED
    LIMIT 1;
    IF NOT FOUND THEN RETURN NULL; END IF;

    UPDATE inspection_job
    SET attempt_no = attempt_no + 1, locked_by = p_worker,
        lease_until = now() + p_lease, updated_at = now()
    WHERE job_id = j.job_id
    RETURNING * INTO j;

    INSERT INTO inspection_job_event (job_id, from_state, to_state, attempt_no, actor)
    VALUES (j.job_id, j.state, j.state, j.attempt_no, p_worker);
    RETURN j;
END $$;

-- 소유권 조건부 상태 전이. 이전 Worker(attempt_no 불일치, lease 만료)는 false를 받는다
CREATE FUNCTION transition_inspection_job(
    p_job_id bigint, p_attempt_no int, p_worker text, p_to_state text,
    p_error_code text DEFAULT NULL, p_lease interval DEFAULT interval '30 seconds')
RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE v_from text; v_retry int;
BEGIN
    SELECT state, retry_count INTO v_from, v_retry FROM inspection_job
    WHERE job_id = p_job_id AND attempt_no = p_attempt_no
      AND locked_by = p_worker AND lease_until > now()
    FOR UPDATE;
    IF NOT FOUND THEN RETURN false; END IF;

    -- 최초 1회 + 재시도 3회를 모두 쓰면 최종 실패
    IF p_to_state = 'FAILED_RETRYABLE' AND v_retry >= 3 THEN
        p_to_state := 'FAILED_FINAL';
    END IF;

    UPDATE inspection_job
    SET state = p_to_state,
        error_code = COALESCE(p_error_code, error_code),
        capture_started_at = CASE WHEN p_to_state = 'CAPTURING' THEN COALESCE(capture_started_at, now())
                                  ELSE capture_started_at END,
        retry_count = retry_count + CASE WHEN p_to_state = 'FAILED_RETRYABLE' THEN 1 ELSE 0 END,
        lease_until = CASE WHEN p_to_state IN ('DONE', 'FAILED_FINAL', 'MISSED') THEN NULL
                           ELSE now() + p_lease END,
        locked_by = CASE WHEN p_to_state IN ('DONE', 'FAILED_FINAL', 'MISSED') THEN NULL
                         ELSE locked_by END,
        updated_at = now()
    WHERE job_id = p_job_id;

    INSERT INTO inspection_job_event (job_id, from_state, to_state, attempt_no, error_code, actor)
    VALUES (p_job_id, v_from, p_to_state, p_attempt_no, p_error_code, p_worker);
    RETURN true;
END $$;

-- =========================================================
-- 9. 조회용 뷰
-- =========================================================
CREATE VIEW v_image_status AS
SELECT DISTINCT ON (inspection_id) inspection_id, status, checked_at
FROM image_check
ORDER BY inspection_id, checked_at DESC, check_id DESC;

CREATE VIEW v_latest_successful_run AS
SELECT DISTINCT ON (job_name) job_name, run_id, finished_at
FROM job_run
WHERE state = 'SUCCEEDED'
ORDER BY job_name, finished_at DESC;

-- 학습 라벨 대상: 최종 판정 + 최초 AI 촬영 존재 + 이미지 정상 + 경로 위반 없음
CREATE VIEW v_training_label AS
SELECT p.product_id, p.dataset_id, f.result AS label, first_ai.captured_at AS cutoff_ts
FROM product p
JOIN inspection f ON f.product_id = p.product_id AND f.is_final
JOIN LATERAL (
    SELECT i.inspection_id, i.captured_at FROM inspection i
    WHERE i.product_id = p.product_id AND i.method = 'AI'
    ORDER BY i.captured_at LIMIT 1
) first_ai ON true
LEFT JOIN v_image_status s ON s.inspection_id = first_ai.inspection_id
WHERE NOT p.route_violation
  AND COALESCE(s.status, 'OK') = 'OK';

-- =========================================================
-- 10. 권한
-- =========================================================
GRANT USAGE ON SCHEMA pilot TO pilot_app;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA pilot TO pilot_app;
GRANT UPDATE ON product, product_process, outbox_event, inspection_job, job_run,
                alert, process_heartbeat TO pilot_app;
GRANT DELETE ON product_alert TO pilot_app;     -- Alert 단위 재계산 (트랜잭션 안에서 delete + insert)
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA pilot TO pilot_app;
-- 그 외 테이블은 UPDATE/DELETE 권한 없음 (append-only trigger와 이중 방어)

COMMIT;
