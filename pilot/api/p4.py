"""P4 FastAPI: 조회, 수동 재판정, 임계값/카메라 설정, 충돌·격리 확인, 리포트 검토 (설계서 3·4.1).

기본 바인딩은 127.0.0.1:8000 (PILOT_API_HOST / PILOT_API_PORT). 수동 재판정·설정 변경은
operator와 reason이 비어 있으면 거부한다. 동기 endpoint(def)라 FastAPI가 스레드풀에서 실행한다.
"""
from __future__ import annotations

import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal

import psycopg.errors as pge
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StringConstraints, model_validator

from pilot import db
from pilot.config import section

log = logging.getLogger("p4_api")
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Limit = Annotated[int, Query(ge=1, le=1000)]
HEARTBEAT_DEAD_S = 60

app = FastAPI(title="Pilot P4 API", version="1.5")


# ---------- 모델 ----------
class ManualJudgement(BaseModel):
    prev_inspection_id: int
    result: Literal["OK", "NG"]
    operator: Text
    reason: Text


class ThresholdRule(BaseModel):
    class_name: Text
    ng_th: float = Field(ge=0, le=1)
    review_th: float = Field(ge=0, le=1)
    severity: Literal["NORMAL", "CRITICAL"] = "NORMAL"

    @model_validator(mode="after")
    def _order(self) -> "ThresholdRule":
        if self.review_th > self.ng_th:
            raise ValueError(f"{self.class_name}: review_th must be <= ng_th")
        return self


class ThresholdSetIn(BaseModel):
    model_id: Text
    version: Text | None = None
    operator: Text
    reason: Text
    rules: list[ThresholdRule] = Field(min_length=1)


class CameraConfigIn(BaseModel):
    version: Text | None = None
    device_id: Text
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    fps: float = Field(gt=0)
    exposure: float | None = None
    focus: float | None = None
    lighting: str | None = None
    roi: dict | None = None
    latency_ms: int = Field(default=0, ge=0)
    operator: Text
    reason: Text


class MessageReviewIn(BaseModel):
    target_type: Literal["CONFLICT", "QUARANTINE"]
    target_id: int
    reviewer: Text
    action: Text
    note: str | None = None


class ReportReviewIn(BaseModel):
    reviewer: Text
    verdict: Literal["PASS", "FAIL"]
    rubric: dict[str, bool]


# ---------- 공통 ----------
def _rows(sql: str, params: tuple = ()) -> list[dict]:
    with db.tx() as conn:
        return conn.execute(sql, params).fetchall()


def _auto_version(prefix: str) -> str:
    return f"{prefix}-{datetime.now(timezone.utc):%Y%m%d%H%M%S%f}"


def class_names(class_map) -> set[str]:
    """class_map는 {id: name} 또는 [name,...] (RT-DETR id2label 형태)."""
    if isinstance(class_map, list):
        return {str(c) for c in class_map}
    if isinstance(class_map, dict):
        vals = list(class_map.values())
        return {str(v) for v in vals} if all(isinstance(v, str) for v in vals) else set(class_map)
    return set()


def resolve_image(path_str: str, root: Path | None = None) -> Path:
    """DB의 이미지 경로를 images 디렉터리 안으로 제한한다 (path traversal 방지)."""
    root = (root or Path(section("paths")["images"])).resolve()
    p = Path(path_str)
    full = (p if p.is_absolute() else root / p).resolve()
    if not full.is_relative_to(root):
        raise HTTPException(403, "image path outside images directory")
    return full


# ---------- 조회 ----------
@app.get("/health")
def health() -> dict:
    try:
        with db.tx() as conn:
            conn.execute("SELECT 1")
        return {"status": "ok", "db": True}
    except Exception:
        log.exception("health: DB 실패")
        return {"status": "degraded", "db": False}


@app.get("/products")
def list_products(dataset_id: str | None = None, limit: Limit = 100, offset: int = Query(0, ge=0)) -> list[dict]:
    """최종 판정이 없으면(REVIEW 대기, MISSED, FAILED_FINAL 등) final_result는 '미판정'."""
    return _rows(
        """SELECT p.product_id, p.dataset_id, p.created_at, p.route_violation,
                  COALESCE(f.result, '미판정') AS final_result, f.method AS final_method,
                  (SELECT i.result FROM inspection i WHERE i.product_id = p.product_id AND i.method = 'AI'
                   ORDER BY i.inspection_id DESC LIMIT 1) AS ai_result,
                  (SELECT i.inspection_id FROM inspection i WHERE i.product_id = p.product_id AND i.method = 'AI'
                   ORDER BY i.inspection_id DESC LIMIT 1) AS ai_inspection_id,
                  (SELECT j.state FROM inspection_job j WHERE j.product_id = p.product_id
                   AND j.dataset_id = p.dataset_id ORDER BY j.job_id DESC LIMIT 1) AS job_state
           FROM product p LEFT JOIN inspection f ON f.product_id = p.product_id AND f.is_final
           WHERE (%s::text IS NULL OR p.dataset_id = %s)
           ORDER BY p.created_at DESC LIMIT %s OFFSET %s""", (dataset_id, dataset_id, limit, offset))


@app.get("/inspections/{inspection_id}")
def inspection_detail(inspection_id: int) -> dict:
    with db.tx() as conn:
        row = conn.execute(
            """SELECT i.*, s.status AS image_status FROM inspection i
               LEFT JOIN v_image_status s ON s.inspection_id = i.inspection_id
               WHERE i.inspection_id = %s""", (inspection_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "inspection not found")
        row["defects"] = conn.execute(
            "SELECT * FROM defect WHERE inspection_id = %s ORDER BY defect_id", (inspection_id,)).fetchall()
    return row


@app.get("/inspections/{inspection_id}/image")
def inspection_image(inspection_id: int) -> FileResponse:
    rows = _rows("SELECT image_path FROM inspection WHERE inspection_id = %s", (inspection_id,))
    if not rows or not rows[0]["image_path"]:
        raise HTTPException(404, "image not recorded")
    path = resolve_image(rows[0]["image_path"])
    if not path.is_file():
        raise HTTPException(404, "image file missing")
    return FileResponse(path)


@app.get("/review-queue")
def review_queue(limit: Limit = 100) -> list[dict]:
    return _rows(
        """SELECT i.inspection_id, i.product_id, i.dataset_id, i.image_path, i.inferred_at, i.threshold_set_id
           FROM inspection i
           WHERE i.method = 'AI' AND i.result = 'REVIEW'
             AND NOT EXISTS (SELECT 1 FROM inspection f WHERE f.product_id = i.product_id AND f.is_final)
           ORDER BY i.inferred_at LIMIT %s""", (limit,))


# ---------- 수동 재판정 ----------
@app.post("/products/{product_id}/manual-judgement", status_code=201)
def manual_judgement(product_id: str, body: ManualJudgement) -> dict:
    try:
        with db.tx() as conn:
            prod = conn.execute("SELECT dataset_id FROM product WHERE product_id = %s FOR UPDATE",
                                (product_id,)).fetchone()
            if prod is None:
                raise HTTPException(404, "product not found")
            if conn.execute("SELECT 1 FROM inspection WHERE product_id = %s AND is_final",
                            (product_id,)).fetchone():
                raise HTTPException(409, "final judgement already exists")
            prev = conn.execute("SELECT image_path, image_sha256, image_size, model_id, threshold_set_id,"
                                " camera_config_id FROM inspection WHERE inspection_id = %s",
                                (body.prev_inspection_id,)).fetchone()
            if prev is None:
                raise HTTPException(422, "prev_inspection_id not found")
            row = conn.execute(
                """INSERT INTO inspection (product_id, dataset_id, method, result, is_final, image_path,
                       image_sha256, image_size, operator, reason, prev_inspection_id)
                   VALUES (%s, %s, 'MANUAL', %s, true, %s, %s, %s, %s, %s, %s)
                   RETURNING inspection_id, decided_at""",
                (product_id, prod["dataset_id"], body.result, prev["image_path"], prev["image_sha256"],
                 prev["image_size"], body.operator, body.reason, body.prev_inspection_id)).fetchone()
    except pge.CheckViolation as e:  # trigger: prev가 같은 제품의 AI REVIEW가 아님
        raise HTTPException(422, f"invalid prev_inspection_id: {e.diag.message_primary}")
    except pge.UniqueViolation:
        raise HTTPException(409, "final judgement already exists")
    log.info("manual judgement product=%s result=%s operator=%s", product_id, body.result, body.operator)
    return {"product_id": product_id, **row}


# ---------- 설정 (append-only) ----------
@app.get("/threshold-sets")
def list_threshold_sets(limit: Limit = 20) -> list[dict]:
    sets = _rows("SELECT * FROM threshold_set ORDER BY threshold_set_id DESC LIMIT %s", (limit,))
    for s in sets:
        s["rules"] = _rows("SELECT class_name, ng_th, review_th, severity FROM threshold_rule "
                           "WHERE threshold_set_id = %s ORDER BY class_name", (s["threshold_set_id"],))
    return sets


@app.post("/threshold-sets", status_code=201)
def create_threshold_set(body: ThresholdSetIn) -> dict:
    names = [r.class_name for r in body.rules]
    if len(set(names)) != len(names):
        raise HTTPException(422, "duplicate class_name in rules")
    version = body.version or _auto_version("th")
    try:
        with db.tx() as conn:
            m = conn.execute("SELECT class_map FROM model_registry WHERE model_id = %s",
                             (body.model_id,)).fetchone()
            if m is None:
                raise HTTPException(404, "model not found")
            expected = class_names(m["class_map"])
            if set(names) != expected:
                raise HTTPException(422, {"missing": sorted(expected - set(names)),
                                          "unknown": sorted(set(names) - expected)})
            sid = conn.execute(
                "INSERT INTO threshold_set (version, model_id, created_by, reason) VALUES (%s, %s, %s, %s) "
                "RETURNING threshold_set_id", (version, body.model_id, body.operator, body.reason)
            ).fetchone()["threshold_set_id"]
            with conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO threshold_rule (threshold_set_id, class_name, ng_th, review_th, severity) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    [(sid, r.class_name, r.ng_th, r.review_th, r.severity) for r in body.rules])
    except pge.UniqueViolation:
        raise HTTPException(409, "version already exists")
    return {"threshold_set_id": sid, "version": version}


@app.get("/camera-configs")
def list_camera_configs(limit: Limit = 20) -> list[dict]:
    return _rows("SELECT * FROM camera_config ORDER BY camera_config_id DESC LIMIT %s", (limit,))


@app.post("/camera-configs", status_code=201)
def create_camera_config(body: CameraConfigIn) -> dict:
    version = body.version or _auto_version("cam")
    from psycopg.types.json import Jsonb
    try:
        with db.tx() as conn:
            row = conn.execute(
                """INSERT INTO camera_config (version, device_id, width, height, fps, exposure, focus, lighting,
                       roi, latency_ms, created_by, reason)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING camera_config_id""",
                (version, body.device_id, body.width, body.height, body.fps, body.exposure, body.focus,
                 body.lighting, Jsonb(body.roi) if body.roi is not None else None, body.latency_ms,
                 body.operator, body.reason)).fetchone()
    except pge.UniqueViolation:
        raise HTTPException(409, "version already exists")
    return {"camera_config_id": row["camera_config_id"], "version": version}


# ---------- 충돌·격리 ----------
_REVIEW_JOIN = "LEFT JOIN message_review r ON r.target_type = %s AND r.target_id = {id}"


@app.get("/conflicts")
def list_conflicts(pending_only: bool = False, limit: Limit = 200) -> list[dict]:
    return _rows(
        f"""SELECT c.conflict_id, c.msg_id, c.topic, c.payload, c.received_ts,
                   r.reviewed_by, r.action, r.reviewed_at
            FROM mqtt_message_conflict c {_REVIEW_JOIN.format(id='c.conflict_id')}
            WHERE (NOT %s OR r.review_id IS NULL) ORDER BY c.conflict_id DESC LIMIT %s""",
        ("CONFLICT", pending_only, limit))


@app.get("/quarantine")
def list_quarantine(pending_only: bool = False, limit: Limit = 200) -> list[dict]:
    return _rows(
        f"""SELECT q.quarantine_id, q.topic, q.payload, q.reason, q.received_ts,
                   r.reviewed_by, r.action, r.reviewed_at
            FROM message_quarantine q {_REVIEW_JOIN.format(id='q.quarantine_id')}
            WHERE (NOT %s OR r.review_id IS NULL) ORDER BY q.quarantine_id DESC LIMIT %s""",
        ("QUARANTINE", pending_only, limit))


@app.post("/message-reviews", status_code=201)
def review_message(body: MessageReviewIn) -> dict:
    table, col = (("mqtt_message_conflict", "conflict_id") if body.target_type == "CONFLICT"
                  else ("message_quarantine", "quarantine_id"))
    try:
        with db.tx() as conn:
            if not conn.execute(f"SELECT 1 FROM {table} WHERE {col} = %s", (body.target_id,)).fetchone():
                raise HTTPException(404, "target not found")
            row = conn.execute(
                "INSERT INTO message_review (target_type, target_id, reviewed_by, action, note) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING review_id, reviewed_at",
                (body.target_type, body.target_id, body.reviewer, body.action, body.note)).fetchone()
    except pge.UniqueViolation:
        raise HTTPException(409, "already reviewed")
    return row


# ---------- 알림·작업·리포트·프로세스 ----------
@app.get("/alerts")
def list_alerts(dataset_id: str | None = None, open_only: bool = False, limit: Limit = 200) -> list[dict]:
    return _rows(
        """SELECT * FROM alert WHERE (%s::text IS NULL OR dataset_id = %s) AND (NOT %s OR end_ts IS NULL)
           ORDER BY start_ts DESC LIMIT %s""", (dataset_id, dataset_id, open_only, limit))


@app.get("/jobs/status")
def job_status() -> dict:
    return {
        "inspection_job": {r["state"]: r["n"] for r in _rows(
            "SELECT state, count(*) AS n FROM inspection_job GROUP BY state")},
        "job_run": {r["state"]: r["n"] for r in _rows("SELECT state, count(*) AS n FROM job_run GROUP BY state")},
    }


@app.get("/reports")
def list_reports(dataset_id: str | None = None, limit: Limit = 50) -> list[dict]:
    return _rows(
        """SELECT report_id, dataset_id, period_start, period_end, model_id, llm_model, fallback_used,
                  jsonb_array_length(validation_errors) AS n_validation_errors, created_at
           FROM report WHERE (%s::text IS NULL OR dataset_id = %s) ORDER BY report_id DESC LIMIT %s""",
        (dataset_id, dataset_id, limit))


@app.get("/reports/{report_id}")
def report_detail(report_id: int) -> dict:
    with db.tx() as conn:
        row = conn.execute("SELECT * FROM report WHERE report_id = %s", (report_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "report not found")
        row["reviews"] = conn.execute("SELECT * FROM report_review WHERE report_id = %s ORDER BY review_id",
                                      (report_id,)).fetchall()
    return row


@app.post("/reports/{report_id}/review", status_code=201)
def review_report(report_id: int, body: ReportReviewIn) -> dict:
    from psycopg.types.json import Jsonb
    with db.tx() as conn:
        if not conn.execute("SELECT 1 FROM report WHERE report_id = %s", (report_id,)).fetchone():
            raise HTTPException(404, "report not found")
        return conn.execute(
            "INSERT INTO report_review (report_id, reviewer, verdict, rubric) VALUES (%s, %s, %s, %s) "
            "RETURNING review_id, reviewed_at", (report_id, body.reviewer, body.verdict, Jsonb(body.rubric))
        ).fetchone()


@app.get("/processes")
def processes() -> list[dict]:
    return _rows("SELECT process_name, pid, status, started_at, heartbeat_at, "
                 "EXTRACT(EPOCH FROM now() - heartbeat_at)::float AS age_s, "
                 "(now() - heartbeat_at) < make_interval(secs => %s) AS alive "
                 "FROM process_heartbeat ORDER BY process_name", (HEARTBEAT_DEAD_S,))


# ---------- 실행 ----------
def main() -> None:
    import uvicorn
    from pilot.proc import ProcessGuard, setup_logging

    setup_logging("p4_api")
    host = os.environ.get("PILOT_API_HOST", "127.0.0.1")
    port = int(os.environ.get("PILOT_API_PORT", "8000"))
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="info"))
    with ProcessGuard("p4_api") as g:
        t = threading.Thread(target=server.run, daemon=True)  # 신호는 ProcessGuard가 받는다
        t.start()
        while not server.started and t.is_alive():
            g.stop.wait(0.1)
        if not server.started and not g.stop.is_set():
            raise SystemExit("p4_api: uvicorn 시작 실패")
        g.ready()
        g.stop.wait()
        server.should_exit = True
        t.join(timeout=10)
    db.close()


if __name__ == "__main__":
    main()
