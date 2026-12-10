"""정합성 점검 Job (설계서 3장·5장): 이미지<->DB 양방향, 미종료 Job, 미발행 Outbox, 경로 위반.

    python -m pilot.ops.integrity
job_run(QUEUED -> RUNNING -> SUCCEEDED)로 기록하고 요약 JSON을 var/logs/integrity_<ts>.json에 쓴다.
job_run 보조 함수는 pilot.analysis.jobrun과 결합하지 않으려고 이 파일에 최소한으로 둔다.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import socket
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pilot import db
from pilot.config import section

log = logging.getLogger("integrity")
JOB_NAME = "integrity"
LEASE = timedelta(minutes=10)
TMP_GRACE = timedelta(minutes=10)
OUTBOX_GRACE_S = 60
ROUTE_IDLE_S = 300      # 마지막 공정이 끝난 지 이만큼 지나야 '다음 공정 없음'을 누락으로 본다
TERMINAL = ("DONE", "FAILED_FINAL", "MISSED")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------- job_run (소유권 조건부 갱신) ----------
@dataclass(frozen=True)
class Run:
    run_id: uuid.UUID
    owner: str


def start_run(conn) -> Run | None:
    """RUNNING이 이미 있으면(만료 전) None. lease가 만료된 RUNNING은 STALE로 돌린다."""
    conn.execute("UPDATE job_run SET state = 'STALE' WHERE job_name = %s AND state = 'RUNNING' "
                 "AND lease_until < now()", (JOB_NAME,))
    if conn.execute("SELECT 1 FROM job_run WHERE job_name = %s AND state = 'RUNNING'", (JOB_NAME,)).fetchone():
        return None
    run = Run(uuid.uuid4(), f"{socket.gethostname()}:{os.getpid()}")
    conn.execute("INSERT INTO job_run (run_id, job_name, state) VALUES (%s, %s, 'QUEUED')", (run.run_id, JOB_NAME))
    conn.execute("UPDATE job_run SET state = 'RUNNING', attempt_no = attempt_no + 1, locked_by = %s, "
                 "lease_until = now() + %s, heartbeat_at = now(), started_at = now() WHERE run_id = %s",
                 (run.owner, LEASE, run.run_id))
    return run


def renew(conn, run: Run) -> None:
    n = conn.execute("UPDATE job_run SET lease_until = now() + %s, heartbeat_at = now() WHERE run_id = %s "
                     "AND locked_by = %s AND state = 'RUNNING' AND lease_until > now()",
                     (LEASE, run.run_id, run.owner)).rowcount
    if n != 1:
        raise RuntimeError("job_run lease lost")


def finish(conn, run: Run, state: str, error: str | None = None) -> None:
    n = conn.execute("UPDATE job_run SET state = %s, error = %s, finished_at = now(), lease_until = NULL "
                     "WHERE run_id = %s AND locked_by = %s AND state = 'RUNNING'",
                     (state, error, run.run_id, run.owner)).rowcount
    if n != 1:
        raise RuntimeError("job_run finish rejected (ownership lost)")


# ---------- 이미지 <-> DB ----------
def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _resolve(root: Path, p: str) -> Path:
    q = Path(p)
    return (q if q.is_absolute() else root / q).resolve()


def check_records(conn, run: Run, images_dir: Path, dataset_id: str | None = None) -> dict:
    """DB -> 파일. 활성 lease가 있는 Job의 이미지는 제외. 상태가 바뀐 경우에만 image_check를 추가한다."""
    rows = conn.execute(
        """SELECT i.inspection_id, i.image_path, i.image_sha256,
                  (SELECT status FROM image_check c WHERE c.inspection_id = i.inspection_id
                   ORDER BY checked_at DESC, check_id DESC LIMIT 1) AS last_status
           FROM inspection i LEFT JOIN inspection_job j ON j.job_id = i.job_id
           WHERE i.method = 'AI' AND i.image_path IS NOT NULL
             AND i.image_path NOT LIKE 'synthetic://%%'   -- 합성 이력 데이터는 파일이 없다 (simdata)
             AND (j.lease_until IS NULL OR j.lease_until < now())
             AND (%s::text IS NULL OR i.dataset_id = %s)""", (dataset_id, dataset_id)).fetchall()
    summary = {"OK": 0, "MISSING": 0, "CORRUPT": 0}
    for r in rows:
        path = _resolve(images_dir, r["image_path"])
        if not path.is_file():
            status, observed = "MISSING", None
        else:
            observed = _sha256(path)
            status = "OK" if observed == r["image_sha256"] else "CORRUPT"
        summary[status] += 1
        if status != r["last_status"]:
            conn.execute("INSERT INTO image_check (inspection_id, status, observed_sha256, job_run_id) "
                         "VALUES (%s, %s, %s, %s)", (r["inspection_id"], status, observed, run.run_id))
    return summary


def _is_referenced(conn, images_dir: Path, path: Path) -> bool:
    """파일을 참조하는 inspection/inspection_job이 있거나, 해당 Job의 lease가 살아 있으면 True."""
    rel = path.relative_to(images_dir).as_posix()
    cands = {rel, str(path), path.as_posix(), path.name}
    if conn.execute("SELECT 1 FROM inspection WHERE image_path = ANY(%s) LIMIT 1", (list(cands),)).fetchone():
        return True
    if conn.execute("SELECT 1 FROM inspection_job WHERE image_path = ANY(%s) LIMIT 1", (list(cands),)).fetchone():
        return True
    m = re.match(r"(\d+)_\d+", path.name)  # {job_id}_{attempt_no}.*
    if m and conn.execute("SELECT 1 FROM inspection_job WHERE job_id = %s AND lease_until > now()",
                          (int(m.group(1)),)).fetchone():
        return True
    return False


def check_orphans(conn, images_dir: Path, quarantine_dir: Path, now: datetime | None = None) -> list[str]:
    """파일 -> DB. 참조 없는 파일을 격리한다. 10분 안의 .tmp는 건드리지 않는다."""
    now = now or utcnow()
    moved: list[str] = []
    root = images_dir.resolve()
    for f in sorted(p for p in root.rglob("*") if p.is_file()):
        age = now - datetime.fromtimestamp(f.stat().st_mtime, timezone.utc)
        if f.suffix == ".tmp" and age < TMP_GRACE:
            continue
        if _is_referenced(conn, root, f):  # 옮기기 직전 DB 재확인
            continue
        quarantine_dir.mkdir(parents=True, exist_ok=True)
        dest = quarantine_dir / f"{now:%Y%m%dT%H%M%S}_{f.relative_to(root).as_posix().replace('/', '__')}"
        shutil.move(str(f), str(dest))
        moved.append(str(dest))
        log.warning("고아 파일 격리: %s", f)
    return moved


# ---------- Job / Outbox ----------
def unfinished_jobs(conn) -> dict:
    rows = conn.execute(
        """SELECT job_id, state, locked_by, lease_until, updated_at FROM inspection_job
           WHERE state <> ALL(%s) AND (lease_until IS NULL OR lease_until < now())
             AND updated_at < now() - interval '5 minutes' ORDER BY job_id LIMIT 100""", (list(TERMINAL),)).fetchall()
    stale_runs = conn.execute("SELECT run_id, job_name FROM job_run WHERE state = 'RUNNING' "
                              "AND lease_until < now()").fetchall()
    return {"count": len(rows), "jobs": rows, "stale_job_runs": stale_runs}


def unpublished_outbox(conn) -> dict:
    r = conn.execute("SELECT count(*) AS n, min(created_at) AS oldest FROM outbox_event "
                     "WHERE published_at IS NULL AND created_at < now() - make_interval(secs => %s)",
                     (OUTBOX_GRACE_S,)).fetchone()
    return {"count": r["n"], "oldest": r["oldest"]}


# ---------- 경로 위반 ----------
def evaluate_route(visits: list[dict], required: set[int], allowed: dict[int, set[str]],
                   finished: bool) -> tuple[list[str], list[str]]:
    """visits: in_ts 순 [{step_no, equipment_id}]. (violations, warnings)를 돌려준다.

    finished=False(진행 중이거나 막 끝난 제품)이면 '필수 공정 누락'은 판단하지 않는다.
    """
    v: list[str] = []
    steps = [x["step_no"] for x in visits]
    if len(steps) != len(set(steps)):
        v.append("duplicate_visit")
    if any(b < a for a, b in zip(steps, steps[1:])):
        v.append("order_change")
    if finished:
        seen, last = set(steps), max(steps, default=0)
        if any(s not in seen for s in required if s <= last) or (steps and last < max(required, default=0)):
            v.append("missing_required_step")
    w = [f"unexpected_equipment:{x['equipment_id']}@{x['step_no']}" for x in visits
         if x["equipment_id"] not in allowed.get(x["step_no"], {x["equipment_id"]})]
    return v, w


def mark_route_violations(conn, dataset_id: str | None = None) -> dict:
    prods = conn.execute(
        """SELECT p.product_id, p.route_version_id,
                  bool_or(pp.status = 'IN_PROGRESS') AS in_progress,
                  max(pp.out_ts) < now() - make_interval(secs => %s) AS idle
           FROM product p JOIN product_process pp ON pp.product_id = p.product_id
           WHERE NOT p.route_violation AND (%s::text IS NULL OR p.dataset_id = %s)
           GROUP BY p.product_id, p.route_version_id""", (ROUTE_IDLE_S, dataset_id, dataset_id)).fetchall()
    routes: dict[str, tuple[set[int], dict[int, set[str]]]] = {}
    marked: dict[str, list[str]] = {}
    warnings: dict[str, list[str]] = {}
    for p in prods:
        rv = p["route_version_id"]
        if rv not in routes:
            req = {r["step_no"] for r in conn.execute(
                "SELECT step_no FROM route_step WHERE route_version_id = %s AND required", (rv,))}
            allowed: dict[int, set[str]] = {}
            for r in conn.execute("SELECT step_no, equipment_id FROM route_step_equipment "
                                  "WHERE route_version_id = %s", (rv,)):
                allowed.setdefault(r["step_no"], set()).add(r["equipment_id"])
            routes[rv] = (req, allowed)
        visits = conn.execute("SELECT step_no, equipment_id FROM product_process WHERE product_id = %s "
                              "ORDER BY in_ts, process_instance_id", (p["product_id"],)).fetchall()
        finished = not p["in_progress"] and bool(p["idle"])
        viol, warn = evaluate_route(visits, *routes[rv], finished=finished)
        if warn:
            warnings[p["product_id"]] = warn
        if viol:
            marked[p["product_id"]] = viol
            conn.execute("UPDATE product SET route_violation = true WHERE product_id = %s", (p["product_id"],))
    return {"checked": len(prods), "marked": marked, "warnings": warnings}


# ---------- 실행 ----------
def run_checks(conn, run: Run, images_dir: Path, quarantine_dir: Path) -> dict:
    out: dict = {}
    out["image_records"] = check_records(conn, run, images_dir)
    renew(conn, run)
    out["orphan_files_quarantined"] = check_orphans(conn, images_dir, quarantine_dir)
    renew(conn, run)
    out["unfinished_jobs"] = unfinished_jobs(conn)
    out["unpublished_outbox"] = unpublished_outbox(conn)
    out["route"] = mark_route_violations(conn)
    return out


def main() -> int:
    from pilot.proc import setup_logging
    setup_logging("integrity")
    paths = section("paths")
    with db.tx() as conn:
        run = start_run(conn)
    if run is None:
        log.error("integrity가 이미 실행 중")
        return 1
    t0 = time.monotonic()
    try:
        with db.tx() as conn:
            summary = run_checks(conn, run, Path(paths["images"]), Path(paths["quarantine"]))
        summary = {"run_id": str(run.run_id), "finished_at": utcnow().isoformat(),
                   "seconds": round(time.monotonic() - t0, 2), **summary}
        out = Path(paths["logs"]) / f"integrity_{utcnow():%Y%m%dT%H%M%S}.json"
        out.write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        with db.tx() as conn:
            finish(conn, run, "SUCCEEDED")
        log.info("integrity 완료 -> %s", out)
        return 0
    except Exception as e:
        log.exception("integrity 실패")
        try:
            with db.tx() as conn:
                finish(conn, run, "FAILED", repr(e)[:500])
        except Exception:
            log.exception("job_run FAILED 기록 실패")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
