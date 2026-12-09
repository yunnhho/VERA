"""P2 Vision Worker (설계서 4.1). python -m pilot.vision.worker [--model-id X] [--fault-capture-delay S]

수신 -> inspection_job 커밋 -> ACK, 메인 루프(동시 처리 1)는 Claim 후 상태 기계를 실행한다.
모든 Job 쓰기는 (job_id, attempt_no, locked_by, lease_until > now()) fencing 조건을 건다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sys
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
import numpy as np
import psycopg
from psycopg.types.json import Jsonb

from pilot import db
from pilot.config import section
from pilot.proc import ProcessGuard, setup_logging, utcnow
from pilot.vision.camera import Camera, CameraError, check_quality, make_camera
from pilot.vision.judge import Rule, judge_image, missing_classes

NAME = "p2_vision"
log = logging.getLogger(NAME)
RETRY_BACKOFF = timedelta(seconds=2)
REQUIRED = ("event_id", "product_id", "dataset_id", "event_type", "ts", "equipment_id", "dwell_end_ts")
PRE_STORE = {"RECEIVED", "CAPTURING", "CAPTURED", "FAILED_RETRYABLE"}


class StartupError(Exception):
    """READY 가 되면 안 되는 초기화 실패."""


class Fenced(Exception):
    """소유권을 잃었다: 이 시도의 쓰기는 거부됐다."""


class StorageFailed(Exception):
    pass


@dataclass(frozen=True)
class Own:
    job_id: int
    attempt_no: int
    worker: str


@dataclass(frozen=True)
class ModelInfo:
    model_id: str
    path: str
    sha256: str
    class_names: tuple[str, ...]


# ------------------------------------------------------------------ fenced DB writes
def transition(own: Own, to_state: str, error_code: str | None = None,
               lease: timedelta | None = None, conn=None) -> bool:
    lease = lease or timedelta(seconds=section("vision")["lease_s"])
    sql = "SELECT transition_inspection_job(%s,%s,%s,%s,%s,%s) AS ok"
    args = (own.job_id, own.attempt_no, own.worker, to_state, error_code, lease)
    if conn is not None:
        return conn.execute(sql, args).fetchone()["ok"]
    with db.tx() as c:
        return c.execute(sql, args).fetchone()["ok"]


def fenced_update(conn, own: Own, **cols) -> bool:
    allowed = {"frame_acquired_at", "image_path", "image_sha256"}
    assert set(cols) <= allowed
    # Windows 의 Python 시계는 DB(now())보다 최대 ~16ms 뒤처질 수 있어 capture_started_at 아래로 내려가지 않게 한다
    sets = ", ".join("frame_acquired_at = GREATEST(%s, capture_started_at)" if k == "frame_acquired_at"
                     else f"{k} = %s" for k in cols)
    cur = conn.execute(f"UPDATE inspection_job SET {sets}, updated_at = now() WHERE job_id = %s AND "
                       "attempt_no = %s AND locked_by = %s AND lease_until > now()",
                       (*cols.values(), own.job_id, own.attempt_no, own.worker))
    return cur.rowcount == 1


def extend_lease(own: Own, lease: timedelta) -> bool:
    with db.tx() as conn:
        cur = conn.execute(
            "UPDATE inspection_job SET lease_until = now() + %s WHERE job_id = %s AND attempt_no = %s "
            "AND locked_by = %s AND lease_until > now() AND state NOT IN ('FAILED_RETRYABLE')",
            (lease, own.job_id, own.attempt_no, own.worker))
        return cur.rowcount == 1


def claim(worker_id: str, lease: timedelta) -> dict | None:
    with db.tx() as conn:
        row = conn.execute("SELECT * FROM claim_inspection_job(%s, %s)", (worker_id, lease)).fetchone()
    return None if row is None or row["job_id"] is None else row


# ------------------------------------------------------------------ model / thresholds / camera config
def load_model_info(model_id: str | None = None) -> ModelInfo:
    with db.tx() as conn:
        if model_id:
            row = conn.execute("SELECT * FROM model_registry WHERE model_id = %s AND model_type = 'RTDETR'",
                               (model_id,)).fetchone()
        else:
            row = conn.execute("SELECT * FROM model_registry WHERE model_type = 'RTDETR' "
                               "ORDER BY created_at DESC LIMIT 1").fetchone()
    if row is None:
        raise StartupError("model_registry 에 RTDETR 모델이 없다")
    cm = row["class_map"]
    names = tuple(cm[k] for k in sorted(cm, key=int)) if isinstance(cm, dict) else tuple(cm)
    return ModelInfo(row["model_id"], row["artifact_path"], row["artifact_sha256"].strip(), names)


def load_rules(info: ModelInfo) -> tuple[int, dict[str, Rule]]:
    """최신 threshold_set 과 규칙. class 누락이면 StartupError."""
    with db.tx() as conn:
        ts = conn.execute("SELECT threshold_set_id FROM threshold_set WHERE model_id = %s "
                          "ORDER BY valid_from DESC, threshold_set_id DESC LIMIT 1", (info.model_id,)).fetchone()
        if ts is None:
            raise StartupError(f"{info.model_id}: threshold_set 없음")
        rows = conn.execute("SELECT * FROM threshold_rule WHERE threshold_set_id = %s",
                            (ts["threshold_set_id"],)).fetchall()
    rules = {r["class_name"]: Rule(float(r["ng_th"]), float(r["review_th"]), r["severity"]) for r in rows}
    if miss := missing_classes(info.class_names, rules):
        raise StartupError(f"threshold_rule 에 없는 class: {miss}")
    return ts["threshold_set_id"], rules


class Cached:
    """loader 결과를 ttl 초 캐시. 갱신 실패나 검증 실패면 이전 값을 유지한다."""

    def __init__(self, loader, ttl_s: float):
        self.loader, self.ttl_s = loader, ttl_s
        self.value = loader()
        self._at = time.monotonic()

    def get(self):
        if time.monotonic() - self._at >= self.ttl_s:
            self._at = time.monotonic()
            try:
                self.value = self.loader()
            except Exception:
                log.exception("캐시 갱신 실패, 이전 값 유지")
        return self.value


def latest_camera_config(camera: Camera | None = None) -> tuple[int, int]:
    """(camera_config_id, latency_ms). 없으면 카메라 정보로 자동 등록한다."""
    q = "SELECT camera_config_id, latency_ms FROM camera_config ORDER BY valid_from DESC, camera_config_id DESC LIMIT 1"
    with db.tx() as conn:
        row = conn.execute(q).fetchone()
        if row is None:
            if camera is None:
                raise StartupError("camera_config 없음")
            d = camera.describe()
            conn.execute("INSERT INTO camera_config (version, device_id, width, height, fps, created_by, reason) "
                         "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                         (f"cam-{utcnow():%Y%m%d%H%M%S}", d["device_id"], d["width"], d["height"], d["fps"],
                          NAME, "자동 등록 (camera_config 없음)"))
            row = conn.execute(q).fetchone()
    return row["camera_config_id"], row["latency_ms"]


# ------------------------------------------------------------------ message ingest
def _quarantine(conn, topic: str, raw: bytes, payload, reason: str) -> None:
    conn.execute("INSERT INTO message_quarantine (topic, payload, raw_payload, reason, received_ts) "
                 "VALUES (%s,%s,%s,%s,now())",
                 (topic, Jsonb(payload) if isinstance(payload, dict) else None,
                  None if isinstance(payload, dict) else raw, reason))


def _aware(s) -> datetime:
    d = datetime.fromisoformat(s)
    if d.tzinfo is None:
        raise ValueError("naive timestamp")
    return d


def ingest_message(topic: str, raw: bytes) -> str:
    """검증 후 job 생성. 'JOB' | 'DUP' | 'DATASET_MISMATCH' | 'SCHEMA_INVALID'. 예외면 ACK 하지 말 것."""
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError("object 아님")
        if any(payload.get(k) in (None, "") for k in REQUIRED):
            raise ValueError("필수 필드 누락")
        event_id = uuid.UUID(str(payload["event_id"]))
        _aware(payload["ts"])
        dwell_end = _aware(payload["dwell_end_ts"])
        if payload["event_type"] != "inspect_arrived":
            raise ValueError("event_type")
    except (ValueError, TypeError, AttributeError):
        with db.tx() as conn:
            _quarantine(conn, topic, raw, locals().get("payload"), "SCHEMA_INVALID")
        return "SCHEMA_INVALID"
    parts = topic.split("/")
    if len(parts) < 2 or parts[1] != payload["dataset_id"]:
        with db.tx() as conn:
            _quarantine(conn, topic, raw, payload, "DATASET_MISMATCH")
        return "DATASET_MISMATCH"
    try:
        with db.tx() as conn:
            cur = conn.execute("INSERT INTO inspection_job (event_id, product_id, dataset_id, equipment_id, dwell_end_ts) "
                               "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (event_id) DO NOTHING",
                               (event_id, payload["product_id"], payload["dataset_id"], payload["equipment_id"],
                                dwell_end))
            return "JOB" if cur.rowcount else "DUP"
    except psycopg.errors.ForeignKeyViolation:
        # 없는 제품·설비를 가리키는 이벤트: 재전달해도 영원히 실패하므로 격리 후 ACK (DB 장애는 예외 전파 → ACK 보류)
        with db.tx() as conn:
            _quarantine(conn, topic, raw, payload, "SCHEMA_INVALID")
        return "SCHEMA_INVALID"


# ------------------------------------------------------------------ worker
class Worker:
    def __init__(self, camera: Camera, detector, info: ModelInfo, worker_id: str = NAME):
        self.cam, self.det, self.info, self.id = camera, detector, info, worker_id
        self.vcfg = section("vision")
        self.lease = timedelta(seconds=self.vcfg["lease_s"])
        self.images = Path(section("paths")["images"])
        self.rules = Cached(lambda: load_rules(info), self.vcfg["threshold_cache_s"])
        self.camcfg = Cached(lambda: latest_camera_config(camera), self.vcfg["threshold_cache_s"])
        self._current: Own | None = None
        self._phase = "CAPTURE"

    # -- main loop helpers
    def run_once(self) -> bool:
        job = claim(self.id, self.lease)
        if job is None:
            return False
        self.process(job)
        return True

    def extend_loop(self, stop: threading.Event) -> None:
        while not stop.wait(self.lease.total_seconds() / 3):
            own = self._current
            if own is not None:
                try:
                    if not extend_lease(own, self.lease):
                        log.warning("lease 연장 실패(소유권 상실) job=%s attempt=%s", own.job_id, own.attempt_no)
                except Exception:
                    log.exception("lease 연장 오류")

    def process(self, job: dict) -> None:
        own = Own(job["job_id"], job["attempt_no"], self.id)
        self._current, self._phase = own, "CAPTURE"
        try:
            self._run(job, own)
        except Fenced:
            log.warning("소유권 상실, 쓰기 폐기 job=%s attempt=%s", own.job_id, own.attempt_no)
        except StorageFailed as e:
            log.error("저장 실패 job=%s: %s", own.job_id, e)
            self._retry(own, "STORAGE_FAILED")
        except CameraError as e:
            self._retry(own, e.code)
        except Exception:
            log.exception("job %s 처리 오류 (phase=%s)", own.job_id, self._phase)
            self._retry(own, "INFERENCE_FAILED" if self._phase == "INFER" else "CAM_DISCONNECTED")
        finally:
            self._current = None

    def _retry(self, own: Own, code: str) -> None:
        self._current = None
        try:
            transition(own, "FAILED_RETRYABLE", code, lease=RETRY_BACKOFF)
        except Exception:
            log.exception("FAILED_RETRYABLE 전이 실패 job=%s", own.job_id)

    def _move(self, own: Own, state: str, code: str | None = None, conn=None) -> None:
        if not transition(own, state, code, conn=conn):
            raise Fenced()

    # -- state machine
    def _run(self, job: dict, own: Own) -> None:
        frame = self._reuse(job)
        if frame is None:
            frame = self._capture(job, own)
            if frame is None:
                return
            self._phase = "QUALITY"
            q = check_quality(frame, self.vcfg)
            if not q.ok:
                log.warning("job %s 이미지 품질 불량 %s", own.job_id, q.reason)
                self._move(own, "FAILED_FINAL", "IMAGE_INVALID")
                return
            path, sha, size, acquired = self._store(frame, own)
        else:
            q = check_quality(frame, self.vcfg)
            path, sha, acquired = job["image_path"], job["image_sha256"].strip(), job["frame_acquired_at"]
            size = Path(path).stat().st_size
            if job["state"] not in ("STORED", "INFERRED"):
                self._move(own, "STORED")
        self._phase = "INFER"
        if job["state"] != "INFERRED":
            self._move(own, "INFERRED")
        tid, rules = self.rules.get()
        min_score = max(min(r.review_th for r in rules.values()), 0.01)
        dets = self.det.predict(frame, min_score)
        verdict, decisions = judge_image(dets, rules)
        self._finish(own, job, dets, decisions, verdict, tid, (path, sha, size, acquired, q))

    def _reuse(self, job: dict) -> np.ndarray | None:
        """재시작 후 확정 파일의 sha256·크기를 검증해 재사용한다. 어긋나면 None(재촬영)."""
        path = job["image_path"]
        if not path:
            return None
        p = Path(path)
        try:
            data = p.read_bytes()
        except OSError:
            return None
        if hashlib.sha256(data).hexdigest() != (job["image_sha256"] or "").strip():
            log.warning("job %s 저장 파일 hash 불일치, 재촬영 시도", job["job_id"])
            return None
        return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)

    def _capture(self, job: dict, own: Own) -> np.ndarray | None:
        if utcnow() > job["dwell_end_ts"]:
            self._move(own, "MISSED", "DWELL_EXPIRED")
            return None
        if job["state"] != "CAPTURING":
            self._move(own, "CAPTURING")
        frame, acquired = self.cam.grab()
        _, latency_ms = self.camcfg.get()
        if acquired - timedelta(milliseconds=latency_ms) > job["dwell_end_ts"]:
            log.warning("job %s dwell 종료 후 프레임, 폐기", own.job_id)
            self._move(own, "MISSED", "DWELL_EXPIRED")
            return None
        with db.tx() as conn:
            if not fenced_update(conn, own, frame_acquired_at=acquired):
                raise Fenced()
            self._move(own, "CAPTURED", conn=conn)
            self._acquired = conn.execute("SELECT frame_acquired_at FROM inspection_job WHERE job_id = %s",
                                          (own.job_id,)).fetchone()["frame_acquired_at"]
        return frame

    def _store(self, frame: np.ndarray, own: Own) -> tuple[str, str, int, datetime]:
        self._phase = "STORE"
        acquired = self._acquired
        day_dir = self.images / acquired.strftime("%Y%m%d")
        final = day_dir / f"{own.job_id}_{own.attempt_no}.png"
        tmp = day_dir / f"{own.job_id}_{own.attempt_no}.{uuid.uuid4().hex[:8]}.tmp"
        try:
            ok, buf = cv2.imencode(".png", frame)
            if not ok:
                raise OSError("PNG 인코딩 실패")
            data = buf.tobytes()
            day_dir.mkdir(parents=True, exist_ok=True)
            with tmp.open("wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, final)
        except OSError as e:
            tmp.unlink(missing_ok=True)
            raise StorageFailed(str(e)) from e
        sha = hashlib.sha256(data).hexdigest()
        with db.tx() as conn:       # 소유권을 잃었으면 파일은 남기고 DB 에는 쓰지 않는다 (점검 Job 이 격리)
            if not fenced_update(conn, own, image_path=str(final), image_sha256=sha):
                raise Fenced()
            self._move(own, "STORED", conn=conn)
        return str(final), sha, len(data), acquired

    def _finish(self, own: Own, job: dict, dets, decisions, verdict: str, tid: int, img) -> None:
        path, sha, size, acquired, q = img
        cam_id, _ = self.camcfg.get()
        with db.tx() as conn:       # 한 트랜잭션: DONE 전이(fencing) + inspection + defect. 실패하면 모두 롤백
            self._move(own, "DONE", conn=conn)
            iid = conn.execute(
                """INSERT INTO inspection (product_id, dataset_id, method, result, is_final, job_id, image_path,
                   image_sha256, image_size, brightness, blur_score, model_id, threshold_set_id, camera_config_id,
                   captured_at, inferred_at) VALUES (%s,%s,'AI',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   RETURNING inspection_id""",
                (job["product_id"], job["dataset_id"], verdict, verdict in ("OK", "NG"), own.job_id, path, sha,
                 size, q.brightness, q.blur_score, self.info.model_id, tid, cam_id, acquired,
                 utcnow())).fetchone()["inspection_id"]
            for d, dec in zip(dets, decisions):
                conn.execute("INSERT INTO defect (inspection_id, class_name, x1, y1, x2, y2, score, decision) "
                             "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                             (iid, d.class_name, d.x1, d.y1, d.x2, d.y2, min(d.score, 1.0), dec))
        log.info("job %s DONE %s (defects=%d)", own.job_id, verdict, len(dets))


# ------------------------------------------------------------------ process entry
def build_worker(model_id: str | None, fault_delay: float) -> Worker:
    from pilot.vision.rtdetr import Detector
    vcfg = section("vision")
    info = load_model_info(model_id)
    load_rules(info)                                      # class 누락이면 여기서 StartupError
    art = Path(info.path) / "model.safetensors"
    if not art.exists() or hashlib.sha256(art.read_bytes()).hexdigest() != info.sha256:
        raise StartupError(f"모델 artifact 없음/hash 불일치: {art}")
    cam = make_camera(vcfg, fault_delay)
    try:
        cam.open()
    except CameraError as e:
        raise StartupError(f"카메라 열기 실패: {e}") from e
    det = Detector(info.path, vcfg["device"], vcfg["input_size"])
    if set(det.class_names) != set(info.class_names):
        raise StartupError("모델 class 가 class_map 과 다르다")
    det.predict(np.zeros((480, 640, 3), np.uint8), 0.5)   # warm-up
    latest_camera_config(cam)
    return Worker(cam, det, info)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="pilot.vision.worker")
    ap.add_argument("--model-id")
    ap.add_argument("--fault-capture-delay", type=float, default=0.0, help="장애 주입: grab 지연(초)")
    args = ap.parse_args(argv)
    setup_logging(NAME)
    from pilot import mqttc
    cfg_line = section("line")
    topic = f"factory/{cfg_line['live_dataset_id']}/{cfg_line['line']}/product/inspect_arrived"
    with ProcessGuard(NAME) as guard:
        try:
            worker = build_worker(args.model_id, args.fault_capture_delay)
        except StartupError as e:
            log.error("기동 실패, READY 하지 않음: %s", e)
            sys.exit(2)
        wake, subscribed = threading.Event(), threading.Event()
        client = mqttc.make_client(NAME, manual_ack=True)

        def on_connect(c, _u, _f, rc, _p):
            if not rc.is_failure:
                c.subscribe(topic, qos=1)

        def on_message(c, _u, msg):
            try:
                res = ingest_message(msg.topic, msg.payload)
                c.ack(msg.mid, msg.qos)
                wake.set()
                log.info("수신 %s -> %s", msg.topic, res)
            except Exception:
                log.exception("메시지 처리 실패, ACK 보류: %s", msg.topic)

        client.on_connect, client.on_message = on_connect, on_message
        client.on_subscribe = lambda *_: subscribed.set()
        mqttc.connect(client, clean_start=False)
        client.loop_start()
        if not subscribed.wait(15):
            log.error("SUBACK 없음, READY 하지 않음")
            sys.exit(3)
        threading.Thread(target=worker.extend_loop, args=(guard.stop,), daemon=True).start()
        guard.ready()                  # 이 시점 이후에만 Claim (dwell 지난 Job 은 claim 시 MISSED)
        try:
            while not guard.stop.is_set():
                try:
                    if not worker.run_once():
                        wake.wait(0.5)
                        wake.clear()
                except Exception:
                    log.exception("메인 루프 오류")
                    guard.stop.wait(1)
        finally:
            client.loop_stop()
            client.disconnect()
            worker.cam.close()
            db.close()


if __name__ == "__main__":
    main()
