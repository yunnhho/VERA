# Linux(Ubuntu) 판: pilot/proc.py 의 이식본. 배포 시 scripts/linux_apply.sh 가 원본 자리에 덮어쓴다.
"""프로세스 공통: OS 파일 잠금, heartbeat, READY 기록, 종료 신호 (설계서 3장 v1.3·v1.5)."""
from __future__ import annotations

import logging
import fcntl
import os
import signal
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

from pilot import db
from pilot.config import section

HEARTBEAT_S = 10


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def setup_logging(name: str) -> logging.Logger:
    log_dir = Path(section("paths")["logs"])
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[logging.StreamHandler(sys.stdout),
                  logging.FileHandler(log_dir / f"{name}.log", encoding="utf-8")],
    )
    return logging.getLogger(name)


class ProcessGuard:
    """lock 파일 + heartbeat + 종료 이벤트. with 블록으로 쓴다.

    lock은 fcntl.flock으로 건다. 프로세스가 죽으면 OS가 풀어주므로
    남은 파일과 살아 있는 프로세스를 구분할 수 있다.
    """

    def __init__(self, name: str):
        self.name = name
        self.stop = threading.Event()
        self._lock_fh = None
        self._hb_thread: threading.Thread | None = None
        self.log = logging.getLogger(name)

    def __enter__(self) -> "ProcessGuard":
        self._acquire_lock()
        signal.signal(signal.SIGINT, self._on_signal)
        signal.signal(signal.SIGTERM, self._on_signal)
        if hasattr(signal, "SIGBREAK"):
            signal.signal(signal.SIGBREAK, self._on_signal)
        self._write_status("STARTING")
        self._hb_thread = threading.Thread(target=self._beat, daemon=True)
        self._hb_thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop.set()
        try:
            self._write_status("STOPPING")
        except Exception:  # DB가 내려간 상태로 종료될 수 있다
            self.log.exception("heartbeat STOPPING 기록 실패")
        if self._lock_fh:
            self._lock_fh.close()

    def ready(self) -> None:
        self._write_status("READY")
        self.log.info("READY")

    def _on_signal(self, signum, _frame) -> None:
        self.log.info("종료 신호 %s", signum)
        self.stop.set()

    def _acquire_lock(self) -> None:
        path = Path(section("paths")["locks"]) / f"{self.name}.lock"
        fh = open(path, "a+")
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            raise SystemExit(f"{self.name}: 이미 실행 중 (lock {path})")
        fh.seek(0)
        fh.truncate()
        fh.write(str(os.getpid()))
        fh.flush()
        self._lock_fh = fh

    def _write_status(self, status: str) -> None:
        with db.tx() as conn:
            conn.execute(
                """INSERT INTO process_heartbeat (process_name, pid, status, started_at, heartbeat_at)
                   VALUES (%s, %s, %s, now(), now())
                   ON CONFLICT (process_name) DO UPDATE
                   SET pid = EXCLUDED.pid, status = EXCLUDED.status, heartbeat_at = now(),
                       started_at = CASE WHEN EXCLUDED.status = 'STARTING'
                                         THEN now() ELSE process_heartbeat.started_at END""",
                (self.name, os.getpid(), status))

    def _beat(self) -> None:
        while not self.stop.wait(HEARTBEAT_S):
            try:
                with db.tx() as conn:
                    conn.execute("UPDATE process_heartbeat SET heartbeat_at = now() "
                                 "WHERE process_name = %s AND pid = %s", (self.name, os.getpid()))
            except Exception:
                self.log.exception("heartbeat 실패")
