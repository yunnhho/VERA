"""job_run Claim / lease / fencing (설계서 4.3 v1.3, 12장 배치 Worker 장애 주입).

- 소유권 = (run_id, attempt_no, locked_by) + lease_until > now(). 소유권을 잃으면 쓰기는 모두 거부된다.
- 결과를 쓰는 트랜잭션은 Run.fenced_tx()로 시작한다: 첫 문장이 소유권 조건의 SELECT ... FOR UPDATE.
"""
from __future__ import annotations

import logging
import os
import threading
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable, Iterator

import psycopg
from psycopg.types.json import Jsonb

from pilot import db
from pilot.config import section

log = logging.getLogger(__name__)
FENCE_SQL = ("SELECT 1 FROM job_run WHERE run_id = %s AND state = 'RUNNING' AND attempt_no = %s "
             "AND locked_by = %s AND lease_until > now()")


class LeaseLost(RuntimeError):
    """소유권(attempt_no/locked_by/lease)을 잃은 Worker의 쓰기 시도."""


@dataclass(frozen=True)
class Claim:
    run_id: str
    job_name: str
    attempt_no: int
    worker: str
    params: dict


def worker_name(proc: str = "p3_batch") -> str:
    return f"{proc}:{os.getpid()}"


def create(job_name: str, params: dict | None = None) -> str:
    run_id = str(uuid.uuid4())
    with db.tx() as c:
        c.execute("INSERT INTO job_run (run_id, job_name, state, params) VALUES (%s, %s, 'QUEUED', %s)",
                  (run_id, job_name, Jsonb(params or {})))
    return run_id


def claim(worker: str, job_name: str | None = None, run_id: str | None = None) -> Claim | None:
    """QUEUED 1건을 SKIP LOCKED로 잡는다. 같은 job_name이 이미 RUNNING이면 None (uq_job_run_one_running)."""
    lease = section("batch")["stale_s"]
    try:
        with db.tx() as c:
            row = c.execute(
                """SELECT run_id FROM job_run j WHERE state = 'QUEUED'
                     AND (%(n)s::text IS NULL OR job_name = %(n)s) AND (%(r)s::uuid IS NULL OR run_id = %(r)s)
                     AND NOT EXISTS (SELECT 1 FROM job_run x WHERE x.job_name = j.job_name AND x.state = 'RUNNING')
                   ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1""",
                {"n": job_name, "r": run_id}).fetchone()
            if row is None:
                return None
            r = c.execute(
                """UPDATE job_run SET state = 'RUNNING', attempt_no = attempt_no + 1, locked_by = %s,
                          lease_until = now() + make_interval(secs => %s), heartbeat_at = now(),
                          started_at = COALESCE(started_at, now())
                   WHERE run_id = %s RETURNING run_id, job_name, attempt_no, params""",
                (worker, lease, row["run_id"])).fetchone()
    except psycopg.errors.UniqueViolation:
        return None
    return Claim(str(r["run_id"]), r["job_name"], r["attempt_no"], worker, r["params"])


def heartbeat(cl: Claim) -> bool:
    """fenced UPDATE. False면 소유권을 잃었다."""
    with db.tx() as c:
        cur = c.execute(
            """UPDATE job_run SET heartbeat_at = now(), lease_until = now() + make_interval(secs => %s)
               WHERE run_id = %s AND state = 'RUNNING' AND attempt_no = %s AND locked_by = %s
                 AND lease_until > now()""",
            (section("batch")["stale_s"], cl.run_id, cl.attempt_no, cl.worker))
        return cur.rowcount == 1


def finish(cl: Claim, ok: bool, error: str | None = None) -> bool:
    with db.tx() as c:
        cur = c.execute(
            """UPDATE job_run SET state = %s, finished_at = now(), error = %s
               WHERE run_id = %s AND state = 'RUNNING' AND attempt_no = %s AND locked_by = %s
                 AND lease_until > now()""",
            ("SUCCEEDED" if ok else "FAILED", error, cl.run_id, cl.attempt_no, cl.worker))
        return cur.rowcount == 1


def sweep_stale(requeue: bool = False) -> list[str]:
    """heartbeat가 stale_s보다 오래된 RUNNING을 STALE로 바꾼다 (어느 프로세스든 호출 가능)."""
    with db.tx() as c:
        rows = c.execute(
            """UPDATE job_run SET state = 'STALE', error = 'heartbeat expired'
               WHERE state = 'RUNNING' AND heartbeat_at < now() - make_interval(secs => %s)
               RETURNING run_id, job_name, params""", (section("batch")["stale_s"],)).fetchall()
    if requeue:
        for r in rows:
            create(r["job_name"], {**r["params"], "retry_of": str(r["run_id"])})
    return [str(r["run_id"]) for r in rows]


class Run:
    """Claim한 job_run 하나. with 블록 동안 heartbeat 스레드가 돈다."""

    def __init__(self, cl: Claim, heartbeat_s: float | None = None):
        self.claim = cl
        self.run_id = cl.run_id
        self.params = cl.params
        self.lost = threading.Event()
        self._stop = threading.Event()
        self._period = heartbeat_s if heartbeat_s is not None else section("batch")["heartbeat_s"]
        self._thread = threading.Thread(target=self._beat, daemon=True)

    def __enter__(self) -> "Run":
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()

    def _beat(self) -> None:
        while not self._stop.wait(self._period):
            try:
                if not heartbeat(self.claim):
                    self.lost.set()
                    log.error("run %s 소유권 상실", self.run_id)
                    return
            except Exception:
                log.exception("heartbeat 실패")

    @contextmanager
    def fenced_tx(self) -> Iterator[psycopg.Connection]:
        """시작할 때 잠금 없이 소유권을 확인하고(빠른 실패), 커밋 직전에 FOR UPDATE로 다시 확인한다.

        job_run 행 잠금을 트랜잭션 내내 잡으면 같은 run의 heartbeat UPDATE가 막혀 lease가 만료된다.
        커밋 직전 확인만으로도 소유권을 잃은 Worker의 쓰기는 커밋 전에 거부된다.
        """
        c = self.claim
        args = (c.run_id, c.attempt_no, c.worker)
        with db.tx() as conn:
            if conn.execute(FENCE_SQL, args).fetchone() is None:
                raise LeaseLost(f"run {c.run_id} attempt {c.attempt_no} 소유권 없음")
            yield conn
            if conn.execute(FENCE_SQL + " FOR UPDATE", args).fetchone() is None:
                raise LeaseLost(f"run {c.run_id} attempt {c.attempt_no} 커밋 직전 소유권 상실")


def execute(job_name: str, fn: Callable[[Run], object], params: dict | None = None,
            worker: str | None = None):
    """job_run 생성 → Claim → fn(run) → 성공/실패 기록. 다른 run이 RUNNING이면 None."""
    worker = worker or worker_name()
    run_id = create(job_name, params)
    cl = claim(worker, run_id=run_id)
    if cl is None:
        log.info("%s: 이미 실행 중, 건너뜀 %s", job_name, run_id)
        with db.tx() as c:
            c.execute("UPDATE job_run SET state = 'FAILED', finished_at = now(), "
                      "error = 'skipped: already running' WHERE run_id = %s AND state = 'QUEUED'", (run_id,))
        return None
    with Run(cl) as run:
        try:
            out = fn(run)
        except Exception as e:
            log.exception("%s 실패", job_name)
            finish(cl, False, f"{type(e).__name__}: {e}"[:2000])
            raise
        if not finish(cl, True):
            raise LeaseLost(f"{job_name} 완료 기록 거부 (소유권 상실)")
        return out
