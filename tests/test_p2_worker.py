"""P2 상태 기계·fencing 테스트 (DB 필요). 검출기는 가짜, 카메라는 FolderCamera."""
import json
import uuid
from datetime import timedelta
from pathlib import Path

import cv2
import numpy as np
import pytest

from pilot import db
from pilot.proc import utcnow
from pilot.vision import worker as W
from pilot.vision.camera import FolderCamera
from pilot.vision.rtdetr import Detection

pytestmark = pytest.mark.db


class FakeDet:
    def __init__(self, dets):
        self.dets, self.calls = dets, 0

    def predict(self, frame, min_score=0.05):
        self.calls += 1
        return list(self.dets)


class BoomCam:
    def open(self): ...
    def grab(self): raise AssertionError("재사용 경로에서는 촬영하면 안 된다")
    def close(self): ...
    def describe(self): return {"device_id": "boom", "width": 64, "height": 64, "fps": 1}


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    tag = uuid.uuid4().hex[:8]
    ds, lot, mid = f"T-{tag}", f"LOT-{tag}", f"T-model-{tag}"
    with db.tx() as c:
        c.execute("INSERT INTO dataset (dataset_id, kind) VALUES (%s,'LIVE')", (ds,))
        c.execute("INSERT INTO material_lot (lot_id, dataset_id, supplier_id) VALUES (%s,%s,'SUP-A')", (lot, ds))
        c.execute("""INSERT INTO model_registry (model_id, model_type, artifact_path, artifact_sha256, class_map,
                     code_commit, env_hash) VALUES (%s,'RTDETR','nowhere',%s,%s::jsonb,'x',%s)""",
                  (mid, "0" * 64, json.dumps({"0": "scratch", "1": "spot"}), "0" * 64))
        tid = c.execute("INSERT INTO threshold_set (version, model_id, created_by, reason) VALUES (%s,%s,'t','t') "
                        "RETURNING threshold_set_id", (f"th-{tag}", mid)).fetchone()["threshold_set_id"]
        c.execute("INSERT INTO threshold_rule VALUES (%s,'scratch',0.5,0.3,'NORMAL')", (tid,))
        c.execute("INSERT INTO threshold_rule VALUES (%s,'spot',0.5,0.3,'CRITICAL')", (tid,))
    cam_dir = tmp_path_factory.mktemp("cam")
    rng = np.random.default_rng(1)
    for i in range(3):
        cv2.imwrite(str(cam_dir / f"f{i}.png"), rng.integers(0, 256, (120, 160, 3), dtype=np.uint8))
    return {"ds": ds, "lot": lot, "model_id": mid, "cam_dir": cam_dir, "images": tmp_path_factory.mktemp("img")}


def _job(env, dwell_in_s=60.0) -> dict:
    pid = f"P-{uuid.uuid4().hex[:8]}"
    with db.tx() as c:
        c.execute("INSERT INTO product (product_id, dataset_id, route_version_id, lot_id, line, shift, created_at) "
                  "VALUES (%s,%s,'R1',%s,'L1','A',now())", (pid, env["ds"], env["lot"]))
        return c.execute("INSERT INTO inspection_job (event_id, product_id, dataset_id, equipment_id, dwell_end_ts) "
                         "VALUES (%s,%s,%s,'EQ-INS-01',%s) RETURNING *",
                         (uuid.uuid4(), pid, env["ds"], utcnow() + timedelta(seconds=dwell_in_s))).fetchone()


def _claim(job_id: int, worker: str = W.NAME, lease_s: int = 30) -> dict:
    """대상 job 만 Claim (claim_inspection_job 과 같은 갱신, 다른 테스트의 job 을 건드리지 않는다)."""
    with db.tx() as c:
        return c.execute("UPDATE inspection_job SET attempt_no = attempt_no + 1, locked_by = %s, "
                         "lease_until = now() + %s WHERE job_id = %s RETURNING *",
                         (worker, timedelta(seconds=lease_s), job_id)).fetchone()


def _get(job_id: int) -> dict:
    with db.tx() as c:
        return c.execute("SELECT * FROM inspection_job WHERE job_id = %s", (job_id,)).fetchone()


def _insp(job_id: int) -> list:
    with db.tx() as c:
        return c.execute("SELECT * FROM inspection WHERE job_id = %s", (job_id,)).fetchall()


def _worker(env, dets=(), cam=None):
    info = W.load_model_info(env["model_id"])
    w = W.Worker(cam or FolderCamera(env["cam_dir"]), FakeDet(dets), info)
    w.images = env["images"]
    return w


def test_fencing_rejects_old_attempt_after_reclaim(env):
    job = _job(env)
    first = _claim(job["job_id"])
    old = W.Own(job["job_id"], first["attempt_no"], W.NAME)
    assert W.transition(old, "CAPTURING")
    with db.tx() as c:                                     # lease 만료
        c.execute("UPDATE inspection_job SET lease_until = now() - interval '1 second' WHERE job_id = %s",
                  (job["job_id"],))
    assert not W.transition(old, "CAPTURED"), "lease 만료 후 재 Claim 전에도 거부"
    second = _claim(job["job_id"])
    new = W.Own(job["job_id"], second["attempt_no"], W.NAME)
    assert second["attempt_no"] == old.attempt_no + 1
    with db.tx() as c:
        assert not W.fenced_update(c, old, image_path="x", image_sha256="0" * 64)
    assert not W.extend_lease(old, timedelta(seconds=30))
    assert W.extend_lease(new, timedelta(seconds=30))
    w = _worker(env, [Detection("scratch", 0.9, 1, 1, 5, 5)])
    with pytest.raises(W.Fenced):                          # 이전 시도의 최종 쓰기는 롤백된다
        w._finish(old, job, w.det.dets, ["NG"], "NG", 1, ("p", "0" * 64, 1, utcnow(),
                  type("Q", (), {"brightness": 1.0, "blur_score": 1.0})()))
    assert _insp(job["job_id"]) == []
    assert _get(job["job_id"])["state"] == "CAPTURING"


def test_happy_path_ng_stores_file_and_inspection(env):
    job = _job(env)
    w = _worker(env, [Detection("scratch", 0.4, 1, 1, 20, 20), Detection("spot", 0.35, 2, 2, 9, 9)])
    w.process(_claim(job["job_id"]))
    done = _get(job["job_id"])
    assert done["state"] == "DONE" and done["locked_by"] is None
    (insp,) = _insp(job["job_id"])
    assert insp["result"] == "NG" and insp["is_final"] and insp["method"] == "AI"   # CRITICAL spot 0.35 -> NG
    p = Path(insp["image_path"])
    assert p.exists() and p.name == f"{job['job_id']}_1.png"
    assert not list(p.parent.glob("*.tmp"))
    with db.tx() as c:
        dec = {r["class_name"]: r["decision"] for r in
               c.execute("SELECT * FROM defect WHERE inspection_id = %s", (insp["inspection_id"],)).fetchall()}
    assert dec == {"scratch": "REVIEW", "spot": "NG"}


def test_review_result_is_not_final(env):
    job = _job(env)
    w = _worker(env, [Detection("scratch", 0.4, 1, 1, 20, 20)])
    w.process(_claim(job["job_id"]))
    (insp,) = _insp(job["job_id"])
    assert insp["result"] == "REVIEW" and not insp["is_final"]


def test_dwell_already_expired_is_missed(env):
    job = _job(env, dwell_in_s=-5)
    w = _worker(env, cam=BoomCam())
    w.process(_claim(job["job_id"]))
    got = _get(job["job_id"])
    assert (got["state"], got["error_code"]) == ("MISSED", "DWELL_EXPIRED")
    assert _insp(job["job_id"]) == []


def test_frame_after_dwell_is_discarded(env):
    job = _job(env, dwell_in_s=0.5)
    w = _worker(env, cam=FolderCamera(env["cam_dir"], delay_s=1.0))
    w.process(_claim(job["job_id"]))
    got = _get(job["job_id"])
    assert (got["state"], got["error_code"]) == ("MISSED", "DWELL_EXPIRED")
    assert got["image_path"] is None and _insp(job["job_id"]) == []


def test_restart_reuses_verified_stored_file_without_capture(env):
    job = _job(env)
    w = _worker(env, [], cam=FolderCamera(env["cam_dir"]))
    own1 = _claim(job["job_id"])
    # 첫 시도: STORED 까지 진행시킨 뒤 죽은 것으로 간주
    o = W.Own(job["job_id"], own1["attempt_no"], W.NAME)
    assert W.transition(o, "CAPTURING")
    frame, acq = w.cam.grab()
    with db.tx() as c:
        assert W.fenced_update(c, o, frame_acquired_at=acq)
        assert W.transition(o, "CAPTURED", conn=c)
    w._acquired = utcnow()
    w._store(frame, o)
    with db.tx() as c:
        c.execute("UPDATE inspection_job SET lease_until = now() - interval '1 second' WHERE job_id = %s",
                  (job["job_id"],))
    stored = _get(job["job_id"])
    assert stored["state"] == "STORED"
    w2 = _worker(env, [Detection("spot", 0.1, 1, 1, 3, 3)], cam=BoomCam())
    w2.process(_claim(job["job_id"]))
    assert _get(job["job_id"])["state"] == "DONE"
    (insp,) = _insp(job["job_id"])
    assert insp["result"] == "OK" and insp["image_path"] == stored["image_path"]


def test_corrupted_stored_file_is_recaptured(env):
    job = _job(env)
    w = _worker(env)
    o1 = _claim(job["job_id"])
    o = W.Own(job["job_id"], o1["attempt_no"], W.NAME)
    W.transition(o, "CAPTURING")
    frame, acq = w.cam.grab()
    with db.tx() as c:
        W.fenced_update(c, o, frame_acquired_at=acq)
        W.transition(o, "CAPTURED", conn=c)
    w._acquired = utcnow()
    path, *_ = w._store(frame, o)
    Path(path).write_bytes(b"tampered")
    with db.tx() as c:
        c.execute("UPDATE inspection_job SET lease_until = now() - interval '1 second' WHERE job_id = %s",
                  (job["job_id"],))
    w.process(_claim(job["job_id"]))
    (insp,) = _insp(job["job_id"])
    assert insp["image_path"].endswith(f"{job['job_id']}_2.png")


def test_storage_failure_is_retryable_and_leaves_no_tmp(env, monkeypatch):
    job = _job(env)
    w = _worker(env)

    def boom(*_a, **_k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(W.os, "replace", boom)
    w.process(_claim(job["job_id"]))
    got = _get(job["job_id"])
    assert (got["state"], got["error_code"], got["retry_count"]) == ("FAILED_RETRYABLE", "STORAGE_FAILED", 1)
    assert not list(Path(env["images"]).rglob(f"{job['job_id']}_*"))


def test_image_quality_failure_is_final(env, tmp_path):
    cv2.imwrite(str(tmp_path / "black.png"), np.zeros((64, 64, 3), np.uint8))
    job = _job(env)
    w = _worker(env, cam=FolderCamera(tmp_path))
    w.process(_claim(job["job_id"]))
    got = _get(job["job_id"])
    assert (got["state"], got["error_code"]) == ("FAILED_FINAL", "IMAGE_INVALID")


def test_missing_threshold_class_means_not_ready(env):
    tag = uuid.uuid4().hex[:8]
    mid = f"T-model-{tag}"
    with db.tx() as c:
        c.execute("""INSERT INTO model_registry (model_id, model_type, artifact_path, artifact_sha256, class_map,
                     code_commit, env_hash) VALUES (%s,'RTDETR','nowhere',%s,%s::jsonb,'x',%s)""",
                  (mid, "0" * 64, json.dumps({"0": "scratch", "1": "spot", "2": "crack"}), "0" * 64))
        tid = c.execute("INSERT INTO threshold_set (version, model_id, created_by, reason) VALUES (%s,%s,'t','t') "
                        "RETURNING threshold_set_id", (f"th-{tag}", mid)).fetchone()["threshold_set_id"]
        c.execute("INSERT INTO threshold_rule VALUES (%s,'scratch',0.5,0.3,'NORMAL')", (tid,))
        c.execute("INSERT INTO threshold_rule VALUES (%s,'spot',0.5,0.3,'NORMAL')", (tid,))
    with pytest.raises(W.StartupError, match="crack"):
        W.load_rules(W.load_model_info(mid))


def test_ingest_validation_and_dedup(env):
    job = _job(env)
    topic = f"factory/{env['ds']}/L1/product/inspect_arrived"
    base = {"event_id": str(uuid.uuid4()), "product_id": job["product_id"], "dataset_id": env["ds"],
            "event_type": "inspect_arrived", "ts": utcnow().isoformat(), "equipment_id": "EQ-INS-01",
            "dwell_end_ts": (utcnow() + timedelta(seconds=5)).isoformat()}
    assert W.ingest_message(topic, json.dumps(base).encode()) == "JOB"
    assert W.ingest_message(topic, json.dumps(base).encode()) == "DUP"
    assert W.ingest_message(topic.replace(env["ds"], "OTHER"), json.dumps(base).encode()) == "DATASET_MISMATCH"
    bad = {k: v for k, v in base.items() if k != "dwell_end_ts"}
    assert W.ingest_message(topic, json.dumps(bad).encode()) == "SCHEMA_INVALID"
    assert W.ingest_message(topic, b"not json") == "SCHEMA_INVALID"


@pytest.mark.gpu
def test_real_detector_end_to_end(env):
    import torch
    if not torch.cuda.is_available():
        pytest.skip("GPU 없음")
    from pilot.vision.rtdetr import Detector
    with db.tx() as c:
        rows = c.execute("SELECT m.model_id, m.artifact_path FROM model_registry m "
                         "WHERE m.model_type = 'RTDETR' ORDER BY m.created_at DESC").fetchall()
    row = None
    for r in rows:                      # 실제 artifact 가 있고 threshold 가 완전한 최신 모델
        if (Path(r["artifact_path"]) / "model.safetensors").exists():
            try:
                W.load_rules(W.load_model_info(r["model_id"]))
                row = r
                break
            except W.StartupError:
                continue
    if row is None:
        pytest.skip("등록된 실제 모델 없음")
    job = _job(env)
    w = _worker(env)
    w.info = W.load_model_info(row["model_id"])
    w.rules = W.Cached(lambda: W.load_rules(w.info), 10)
    w.det = Detector(row["artifact_path"], "cuda")
    w.process(_claim(job["job_id"]))
    assert _get(job["job_id"])["state"] == "DONE"
