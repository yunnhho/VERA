"""생성 데이터를 COPY로 한 트랜잭션에 적재하고 건수를 검증한다 (설계서 4.2 v1.4/v1.5)."""
from __future__ import annotations

import io
import logging

import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from pilot.analysis.simdata import CLASSES, SYNTH_MODEL_ID, GenConfig, Generated

log = logging.getLogger(__name__)
CHUNK = 200_000
COLS = {
    "material_lot": ["lot_id", "dataset_id", "supplier_id", "grade", "params"],
    "product": ["product_id", "dataset_id", "route_version_id", "lot_id", "line", "shift",
                "route_violation", "created_at"],
    "product_process": ["product_id", "equipment_id", "step_no", "visit_seq", "status", "in_ts", "out_ts",
                        "resume_count"],
    "mqtt_message": ["msg_id", "dataset_id", "source", "topic", "payload", "payload_hash", "event_ts",
                     "received_ts"],
    "sensor_reading": ["msg_id", "metric", "dataset_id", "equipment_id", "event_ts", "received_ts", "value",
                       "quality_flag"],
    "process_param": ["msg_id", "param", "dataset_id", "equipment_id", "event_ts", "received_ts", "set_value",
                      "actual_value", "quality_flag"],
    "maintenance_log": ["dataset_id", "equipment_id", "ts", "recorded_at", "type"],
    "alert": ["dataset_id", "equipment_id", "metric", "rule", "rule_version", "start_ts", "end_ts", "detected_at"],
    "inspection_job": ["event_id", "product_id", "dataset_id", "equipment_id", "state", "error_code", "attempt_no",
                       "dwell_end_ts", "capture_started_at", "frame_acquired_at", "image_path", "image_sha256",
                       "created_at"],
    "inspection": ["product_id", "dataset_id", "method", "result", "is_final", "job_id", "image_path",
                   "image_sha256", "image_size", "brightness", "blur_score", "model_id", "threshold_set_id",
                   "camera_config_id", "captured_at", "inferred_at", "decided_at"],
    "defect": ["inspection_id", "class_name", "x1", "y1", "x2", "y2", "score", "decision"],
}
INSPECTION_MANUAL_COLS = ["product_id", "dataset_id", "method", "result", "is_final", "operator", "reason",
                          "prev_inspection_id", "decided_at"]


def ensure_synthetic_refs(conn: psycopg.Connection) -> tuple[int, int]:
    """가짜 비전 모델 + 임계값 세트 (A/B 이력용 placeholder). 반환: (threshold_set_id, camera_config_id)."""
    conn.execute(
        """INSERT INTO model_registry (model_id, model_type, artifact_path, artifact_sha256, class_map,
                                       code_commit, env_hash)
           VALUES (%s, 'RTDETR', 'synthetic://none', %s, %s, 'synthetic', %s) ON CONFLICT DO NOTHING""",
        (SYNTH_MODEL_ID, "0" * 64, Jsonb({str(i): c for i, c in enumerate(CLASSES)}), "0" * 64))
    row = conn.execute("SELECT threshold_set_id FROM threshold_set WHERE version = 'synthetic-v0'").fetchone()
    if row is None:
        row = conn.execute(
            """INSERT INTO threshold_set (version, model_id, created_by, reason)
               VALUES ('synthetic-v0', %s, 'system', 'A/B 합성 이력용 placeholder') RETURNING threshold_set_id""",
            (SYNTH_MODEL_ID,)).fetchone()
        for c in CLASSES:
            conn.execute("INSERT INTO threshold_rule VALUES (%s, %s, 0.5, 0.3, 'NORMAL')", (row["threshold_set_id"], c))
    cam = conn.execute("SELECT camera_config_id FROM camera_config WHERE version = 'cam-v1'").fetchone()
    if cam is None:
        raise RuntimeError("camera_config cam-v1 없음: sql/seed_master.sql을 먼저 적용하세요")
    return row["threshold_set_id"], cam["camera_config_id"]


def copy_frame(conn: psycopg.Connection, table: str, df: pd.DataFrame, cols: list[str]) -> None:
    sql = f"COPY {table} ({', '.join(cols)}) FROM STDIN (FORMAT csv)"
    with conn.cursor() as cur, cur.copy(sql) as cp:
        for i in range(0, len(df), CHUNK):
            buf = io.StringIO()
            df.iloc[i:i + CHUNK][cols].to_csv(buf, index=False, header=False)
            cp.write(buf.getvalue())


def load(conn: psycopg.Connection, cfg: GenConfig, gen: Generated) -> dict[str, int]:
    """호출자가 트랜잭션을 연다 (한 트랜잭션: 실패하면 전부 롤백, append-only라 부분 적재는 지울 수 없다)."""
    T = gen.tables
    conn.execute("INSERT INTO dataset (dataset_id, kind, seed, generator_version, params) VALUES (%s,%s,%s,%s,%s)",
                 (cfg.dataset_id, cfg.kind, cfg.seed, gen.dataset_params["generator"]["version"],
                  Jsonb(gen.dataset_params)))
    ts_id, cam_id = ensure_synthetic_refs(conn)
    for t in ("material_lot", "product", "product_process", "mqtt_message", "sensor_reading",
              "process_param", "maintenance_log", "alert", "inspection_job"):
        copy_frame(conn, t, T[t], COLS[t])
        log.info("COPY %s %d", t, len(T[t]))
    jobs = {r["product_id"]: r["job_id"] for r in conn.execute(
        "SELECT product_id, job_id FROM inspection_job WHERE dataset_id = %s", (cfg.dataset_id,))}
    ai = T["inspection"].assign(job_id=lambda d: d.product_id.map(jobs),
                                threshold_set_id=ts_id, camera_config_id=cam_id)
    copy_frame(conn, "inspection", ai, COLS["inspection"])
    ids = {(r["product_id"], r["method"]): r["inspection_id"] for r in conn.execute(
        "SELECT product_id, method, inspection_id FROM inspection WHERE dataset_id = %s", (cfg.dataset_id,))}
    df = T["defect"].assign(inspection_id=lambda d: d.product_id.map(lambda p: ids[(p, "AI")]))
    copy_frame(conn, "defect", df, COLS["defect"])
    man = T["inspection_manual"].assign(
        method="MANUAL", is_final=True, prev_inspection_id=lambda d: d.product_id.map(lambda p: ids[(p, "AI")]))
    copy_frame(conn, "inspection", man, INSPECTION_MANUAL_COLS)
    return verify_counts(conn, cfg.dataset_id, gen.expected_counts)


def verify_counts(conn: psycopg.Connection, dataset_id: str, expected: dict[str, int]) -> dict[str, int]:
    """생성기 건수 == DB 건수. 불일치면 예외 (트랜잭션 롤백). 격리 0건도 확인."""
    q = {
        "material_lot": "SELECT count(*) FROM material_lot WHERE dataset_id = %s",
        "product": "SELECT count(*) FROM product WHERE dataset_id = %s",
        "product_process": "SELECT count(*) FROM product_process pp JOIN product p USING (product_id) WHERE p.dataset_id = %s",
        "mqtt_message": "SELECT count(*) FROM mqtt_message WHERE dataset_id = %s",
        "sensor_reading": "SELECT count(*) FROM sensor_reading WHERE dataset_id = %s",
        "process_param": "SELECT count(*) FROM process_param WHERE dataset_id = %s",
        "maintenance_log": "SELECT count(*) FROM maintenance_log WHERE dataset_id = %s",
        "alert": "SELECT count(*) FROM alert WHERE dataset_id = %s",
        "inspection_job": "SELECT count(*) FROM inspection_job WHERE dataset_id = %s",
        "inspection": "SELECT count(*) FROM inspection WHERE dataset_id = %s",
        "defect": "SELECT count(*) FROM defect d JOIN inspection i USING (inspection_id) WHERE i.dataset_id = %s",
    }
    exp = dict(expected)
    exp["inspection"] = expected["inspection"] + expected["inspection_manual"]
    got = {k: conn.execute(sql, (dataset_id,)).fetchone()["count"] for k, sql in q.items()}
    bad = {k: (exp[k], got[k]) for k in got if exp[k] != got[k]}
    quarantined = conn.execute("SELECT count(*) FROM message_quarantine WHERE topic LIKE %s",
                               (f"factory/{dataset_id}/%",)).fetchone()["count"]
    if bad or quarantined:
        raise RuntimeError(f"적재 건수 불일치 {bad} 격리 {quarantined}")
    return got
