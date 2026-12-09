"""P4/무결성 테스트용 DB 픽스처. append-only라 지울 수 없으므로 고유 id만 쓴다."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone


def uid() -> str:
    return uuid.uuid4().hex[:8]


def seed_inspection(conn, result: str = "REVIEW", image_path: str | None = None,
                    sha: str | None = None, classes: tuple[str, ...] = ("scratch", "dent")) -> dict:
    """dataset/lot/product/model/threshold/job + AI inspection 한 세트를 넣는다."""
    t = uid()
    ds, pid, lot, model = f"T-{t}", f"P-{t}", f"LOT-{t}", f"m-{t}"
    now = datetime.now(timezone.utc)
    sha = sha or "0" * 64
    ex = conn.execute
    ex("INSERT INTO dataset (dataset_id, kind) VALUES (%s, 'LIVE')", (ds,))
    ex("INSERT INTO material_lot (lot_id, dataset_id, supplier_id) VALUES (%s, %s, 'SUP-A')", (lot, ds))
    ex("INSERT INTO product (product_id, dataset_id, route_version_id, lot_id, line, shift, created_at) "
       "VALUES (%s, %s, 'R1', %s, 'L1', 'A', %s)", (pid, ds, lot, now))
    ex("INSERT INTO model_registry (model_id, model_type, artifact_path, artifact_sha256, class_map, "
       "code_commit, env_hash) VALUES (%s, 'RTDETR', 'x', %s, %s::jsonb, 'c', %s)",
       (model, sha, json.dumps({str(i): c for i, c in enumerate(classes)}), sha))
    ts = ex("INSERT INTO threshold_set (version, model_id, created_by, reason) VALUES (%s, %s, 't', 't') "
            "RETURNING threshold_set_id", (f"th-{t}", model)).fetchone()["threshold_set_id"]
    cam = ex("SELECT camera_config_id FROM camera_config ORDER BY camera_config_id LIMIT 1").fetchone()[
        "camera_config_id"]
    job = ex("INSERT INTO inspection_job (event_id, product_id, dataset_id, equipment_id, state, dwell_end_ts, "
             "capture_started_at, frame_acquired_at, image_path, image_sha256) "
             "VALUES (%s, %s, %s, 'EQ-INS-01', 'DONE', %s, %s, %s, %s, %s) RETURNING job_id",
             (str(uuid.uuid4()), pid, ds, now + timedelta(minutes=1), now, now,
              image_path or f"{t}.png", sha)).fetchone()["job_id"]
    iid = ex("INSERT INTO inspection (product_id, dataset_id, method, result, is_final, job_id, image_path, "
             "image_sha256, image_size, model_id, threshold_set_id, camera_config_id, captured_at, inferred_at) "
             "VALUES (%s, %s, 'AI', %s, %s, %s, %s, %s, 1, %s, %s, %s, %s, %s) RETURNING inspection_id",
             (pid, ds, result, result != "REVIEW", job, image_path or f"{t}.png", sha, model, ts, cam,
              now, now)).fetchone()["inspection_id"]
    return {"dataset_id": ds, "product_id": pid, "inspection_id": iid, "job_id": job, "model_id": model,
            "threshold_set_id": ts}
