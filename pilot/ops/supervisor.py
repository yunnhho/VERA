"""프로세스 감독 (설계서 3장 v1.3~v1.5).

    python -m pilot.ops.supervisor start|stop|status [--only p1,p2,...]
start는 전제 서비스를 확인하고 P1 -> P2 -> sim_production -> P3 -> P4 -> P5 순서로 READY를 확인하며 띄운 뒤
감시 루프를 돈다(foreground). stop은 stop 요청 파일을 남기고 감독자가 종료할 때까지 기다린다.
"""
from __future__ import annotations

import ctypes
import json
import logging
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import psutil

from pilot import db
from pilot.config import ROOT, section

log = logging.getLogger("supervisor")
PY = sys.executable
NORMAL, BELOW_NORMAL = 0x00000020, 0x00004000
NEW_GROUP = 0x00000200  # CREATE_NEW_PROCESS_GROUP
ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
WINDOW_S = 600.0
STOP_GRACE_S = 20.0
POLL_S = 5.0
P5_PORT = 8501


@dataclass(frozen=True)
class Spec:
    name: str
    cmd: tuple[str, ...]
    priority: int = NORMAL
    health_url: str | None = None   # 있으면 heartbeat 대신 HTTP로 READY/생존을 본다 (Streamlit은 세션이 있어야 heartbeat를 쓴다)


# 기동 순서 = 이 순서. sim_sensor는 P1 바로 뒤.
SPECS: tuple[Spec, ...] = (
    Spec("p1_ingestor", (PY, "-m", "pilot.ingest.p1")),
    Spec("sim_sensor", (PY, "-m", "pilot.sim.sensor")),
    Spec("p2_vision", (PY, "-m", "pilot.vision.worker")),
    Spec("sim_production", (PY, "-m", "pilot.sim.production")),
    Spec("p3_batch", (PY, "-m", "pilot.batch.p3"), BELOW_NORMAL),
    Spec("p4_api", (PY, "-m", "pilot.api.p4")),
    Spec("p5_ui", (PY, "-m", "streamlit", "run", "pilot/ui/p5.py", "--server.address", "127.0.0.1",
                   "--server.port", str(P5_PORT), "--server.headless", "true",
                   "--browser.gatherUsageStats", "false"), NORMAL, f"http://127.0.0.1:{P5_PORT}/_stcore/health"),
)
ALIASES = {"p1": "p1_ingestor", "p2": "p2_vision", "p3": "p3_batch", "p4": "p4_api", "p5": "p5_ui",
           "sim": "sim_production"}


# ---------- 재시작 정책 (순수 로직) ----------
@dataclass
class Backoff:
    """재시작 간격: start부터 두 배씩 max까지. window 안의 재시작이 limit회를 넘으면 포기."""
    start: float = 5.0
    max: float = 300.0
    limit: int = 5
    window: float = WINDOW_S
    restarts: list[float] = field(default_factory=list)
    streak: int = 0
    last_restart: float | None = None

    def next_delay(self, now: float) -> float | None:
        """실패를 기록하고 재시작까지 기다릴 초를 돌려준다. None이면 재시작 중단(CRITICAL)."""
        self.restarts = [t for t in self.restarts if now - t < self.window]
        if len(self.restarts) >= self.limit:
            return None
        if self.last_restart is not None and now - self.last_restart >= self.window:
            self.streak = 0   # 한동안 안정적이었다
        delay = min(self.max, self.start * 2 ** self.streak)
        self.streak += 1
        self.restarts.append(now)
        self.last_restart = now
        return delay


# ---------- 환경 점검 ----------
def port_open(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def http_ok(url: str, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 (localhost 고정)
            return r.status == 200
    except OSError:
        return False


def service_running(name: str) -> bool:
    # sc 출력은 콘솔 코드페이지(cp949)라 text 디코딩하면 UTF-8 모드에서 실패한다. 바이트로 비교한다.
    out = subprocess.run(["sc", "query", name], capture_output=True).stdout or b""
    return b"RUNNING" in out


def preflight() -> list[str]:
    errs = []
    mq = section("mqtt")
    if not (service_running("postgresql-x64-16") and port_open("localhost", 5432)):
        errs.append("PostgreSQL 서비스/포트(5432) 사용 불가")
    if not (service_running("mosquitto") and port_open(mq["host"], mq["port"])):
        errs.append("Mosquitto 서비스/포트 사용 불가")
    ollama = section("llm")["host"] + "/api/version"
    if not http_ok(ollama):
        log.info("Ollama 응답 없음 -> scripts/ollama_cpu.ps1 실행")
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(ROOT / "scripts" / "ollama_cpu.ps1")], capture_output=True, timeout=90)
        if not http_ok(ollama):
            errs.append("Ollama 사용 불가")
    return errs


# ---------- 상태 파일 ----------
def _locks() -> Path:
    return Path(section("paths")["locks"])


def state_path() -> Path:
    return _locks() / "supervisor.state.json"


def stop_path() -> Path:
    return _locks() / "supervisor.stop"


def read_state() -> dict:
    p = state_path()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def pid_alive(pid: int | None) -> bool:
    return bool(pid) and psutil.pid_exists(pid) and psutil.Process(pid).status() != psutil.STATUS_ZOMBIE


def kill_tree(pid: int, grace: float = 0.0) -> None:
    try:
        root = psutil.Process(pid)
    except psutil.NoSuchProcess:
        return
    procs = root.children(recursive=True) + [root]
    for p in procs:
        try:
            p.kill()
        except psutil.NoSuchProcess:
            pass
    psutil.wait_procs(procs, timeout=5)


def stop_tree(pid: int, grace: float = STOP_GRACE_S) -> None:
    """CTRL_BREAK로 정상 종료를 요청하고 grace 안에 안 끝나면 강제 종료한다."""
    if not pid_alive(pid):
        return
    try:
        os.kill(pid, signal.CTRL_BREAK_EVENT)  # 새 프로세스 그룹의 leader pid
    except OSError:
        pass
    try:
        psutil.Process(pid).wait(timeout=grace)
    except (psutil.TimeoutExpired, psutil.NoSuchProcess):
        pass
    kill_tree(pid)


# ---------- 감독자 ----------
@dataclass
class Managed:
    spec: Spec
    popen: subprocess.Popen | None = None
    started_at: datetime | None = None
    backoff: Backoff = field(default_factory=Backoff)
    restart_at: float | None = None
    gave_up: bool = False
    http_fail_since: float | None = None   # HTTP health 연속 실패 시작 (heartbeat와 같은 유예를 준다)


class Supervisor:
    def __init__(self, only: list[str] | None = None):
        cfg = section("supervisor")
        self.cfg = cfg
        names = {ALIASES.get(n, n) for n in only} if only else None
        self.items = [Managed(s, backoff=Backoff(cfg["backoff_start_s"], cfg["backoff_max_s"],
                                                 cfg["max_restarts_10min"]))
                      for s in SPECS if names is None or s.name in names]
        self.logs = Path(section("paths")["logs"])

    # --- 기동 ---
    def launch(self, m: Managed) -> None:
        out = open(self.logs / f"{m.spec.name}.out", "ab")
        m.started_at = datetime.now(timezone.utc)
        m.popen = subprocess.Popen(list(m.spec.cmd), cwd=ROOT, stdout=out, stderr=subprocess.STDOUT,
                                   creationflags=NEW_GROUP | m.spec.priority)
        log.info("%s 시작 pid=%s", m.spec.name, m.popen.pid)
        self.save_state()

    def is_ready(self, m: Managed) -> bool:
        if m.spec.health_url:
            return http_ok(m.spec.health_url)
        try:
            with db.tx() as conn:
                return conn.execute("SELECT 1 FROM process_heartbeat WHERE process_name = %s AND status = 'READY' "
                                    "AND heartbeat_at >= %s", (m.spec.name, m.started_at)).fetchone() is not None
        except Exception as e:
            log.warning("READY 조회 실패(DB?): %s", e)
            return False

    def wait_ready(self, m: Managed) -> bool:
        deadline = time.monotonic() + self.cfg["ready_timeout_s"]
        while time.monotonic() < deadline:
            if m.popen.poll() is not None:
                log.error("%s가 READY 전에 종료 (exit %s)", m.spec.name, m.popen.returncode)
                return False
            if self.is_ready(m):
                log.info("%s READY", m.spec.name)
                return True
            time.sleep(1)
        log.error("%s READY 제한 시간(%ss) 초과", m.spec.name, self.cfg["ready_timeout_s"])
        return False

    def start_all(self) -> bool:
        for m in self.items:
            self.launch(m)
            if not self.wait_ready(m):
                # ponytail: 운영용 alert 테이블이 없다(alert는 equipment/metric 필수). 로그만 남긴다.
                log.critical("기동 실패: %s -> 전체 중지", m.spec.name)
                self.stop_all()
                return False
        return True

    # --- 감시 ---
    def unhealthy(self, m: Managed) -> str | None:
        if m.popen is None or m.popen.poll() is not None:
            return "프로세스 종료"
        if m.spec.health_url:
            return self._http_unhealthy(m, time.monotonic())
        try:
            with db.tx() as conn:
                r = conn.execute("SELECT status, EXTRACT(EPOCH FROM now() - heartbeat_at)::float AS age "
                                 "FROM process_heartbeat WHERE process_name = %s", (m.spec.name,)).fetchone()
        except Exception as e:  # DB 중단 중에는 heartbeat를 판단할 수 없다: 살아 있는 프로세스를 죽이지 않는다
            log.warning("heartbeat 조회 실패(DB?): %s", e)
            return None
        if r and r["status"] != "STOPPING" and r["age"] > self.cfg["heartbeat_dead_s"]:
            return f"heartbeat {r['age']:.0f}s 끊김"
        return None

    def _http_unhealthy(self, m: Managed, now: float) -> str | None:
        """한 번의 느린 응답으로 재시작하지 않는다: heartbeat_dead_s 동안 계속 실패해야 이상."""
        if http_ok(m.spec.health_url):
            m.http_fail_since = None
            return None
        if m.http_fail_since is None:
            m.http_fail_since = now
            log.warning("%s HTTP health 실패 (유예 %ss)", m.spec.name, self.cfg["heartbeat_dead_s"])
        if now - m.http_fail_since < self.cfg["heartbeat_dead_s"]:
            return None
        m.http_fail_since = None
        return f"HTTP health {self.cfg['heartbeat_dead_s']}s 연속 실패"

    def check(self, m: Managed, now: float) -> None:
        if m.gave_up:
            return
        if m.restart_at is not None:
            if now >= m.restart_at:
                m.restart_at = None
                self.restart(m)
            return
        why = self.unhealthy(m)
        if why is None:
            return
        log.error("%s 이상: %s", m.spec.name, why)
        if m.popen is not None:
            kill_tree(m.popen.pid)   # heartbeat가 끊긴 살아 있는 프로세스는 먼저 강제 종료
        delay = m.backoff.next_delay(now)
        if delay is None:
            m.gave_up = True
            log.critical("%s: %d분 안에 %d회 넘게 재시작 -> 재시작 중단", m.spec.name,
                         int(m.backoff.window // 60), m.backoff.limit)
            return
        m.restart_at = now + delay
        log.warning("%s %.0fs 뒤 재시작", m.spec.name, delay)

    def restart(self, m: Managed) -> None:
        self.launch(m)
        if not self.wait_ready(m):  # ponytail: READY 대기 동안 다른 프로세스 감시가 멈춘다 (최대 ready_timeout_s)
            kill_tree(m.popen.pid)

    # --- 종료 ---
    def stop_all(self) -> None:
        for m in reversed(self.items):
            if m.popen is not None:
                stop_tree(m.popen.pid)
        self.save_state()

    def save_state(self) -> None:
        procs = {m.spec.name: {"pid": m.popen.pid, "started_at": m.started_at.isoformat(),
                               "gave_up": m.gave_up} for m in self.items if m.popen}
        state_path().write_text(json.dumps({"supervisor_pid": os.getpid(), "processes": procs}, indent=1),
                                encoding="utf-8")

    def run(self) -> int:
        stopping = False

        def on_signal(*_):
            nonlocal stopping
            stopping = True
        for s in (signal.SIGINT, signal.SIGTERM, signal.SIGBREAK):
            signal.signal(s, on_signal)
        stop_path().unlink(missing_ok=True)
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)  # 절전 방지
        try:
            if not self.start_all():
                return 2
            integrity = subprocess.Popen([PY, "-m", "pilot.ops.integrity"], cwd=ROOT,
                                         stdout=open(self.logs / "integrity.out", "ab"),
                                         stderr=subprocess.STDOUT, creationflags=BELOW_NORMAL)
            reported = False
            while not stopping and not stop_path().exists():
                now = time.monotonic()
                for m in self.items:
                    try:
                        self.check(m, now)
                    except Exception:   # 감독자는 어떤 예외에도 감시를 멈추지 않는다
                        log.exception("%s 점검 중 오류", m.spec.name)
                if not reported and integrity.poll() is not None:
                    log.info("정합성 점검 종료 exit=%s", integrity.returncode)
                    reported = True
                time.sleep(POLL_S)
            log.info("종료 요청 -> 전체 중지")
            self.stop_all()
            return 0
        except BaseException:
            log.exception("감독자 비정상 종료 -> 자식 프로세스 중지")
            self.stop_all()
            raise
        finally:
            ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
            state_path().unlink(missing_ok=True)
            stop_path().unlink(missing_ok=True)
            db.close()


# ---------- 명령 ----------
def cmd_start(only: list[str] | None) -> int:
    st = read_state()
    if pid_alive(st.get("supervisor_pid")) and st.get("supervisor_pid") != os.getpid():
        log.error("감독자가 이미 실행 중 (pid %s)", st["supervisor_pid"])
        return 1
    if errs := preflight():
        for e in errs:
            log.error(e)
        return 2
    cleanup_orphans()
    return Supervisor(only).run()


def cleanup_orphans() -> None:
    """이전 감독자가 비정상 종료하며 남긴 자식을 정리한다 (명령줄로 식별; lock 파일은 잠긴 동안 못 읽는다)."""
    me = os.getpid()
    for proc in psutil.process_iter(["pid", "cmdline"]):
        cmd = proc.info["cmdline"] or []
        spec = next((sp for sp in SPECS if sp.cmd[1:3] == tuple(cmd[1:3])), None)
        if spec and proc.info["pid"] != me:
            log.warning("고아 프로세스 정리: %s pid=%s", spec.name, proc.info["pid"])
            kill_tree(proc.info["pid"])


def cmd_stop() -> int:
    st = read_state()
    sup = st.get("supervisor_pid")
    if pid_alive(sup):
        stop_path().write_text("stop")
        deadline = time.monotonic() + STOP_GRACE_S * 3
        while pid_alive(sup) and time.monotonic() < deadline:
            time.sleep(1)
        if pid_alive(sup):
            kill_tree(sup)
    else:  # 감독자가 이미 죽었으면 상태 파일의 자식들을 직접 정리한다
        for info in reversed(list(st.get("processes", {}).values())):
            stop_tree(info["pid"])
    state_path().unlink(missing_ok=True)
    stop_path().unlink(missing_ok=True)
    return 0


def cmd_status() -> int:
    st = read_state()
    sys.stdout.write(f"supervisor pid={st.get('supervisor_pid')} alive={pid_alive(st.get('supervisor_pid'))}\n")
    with db.tx() as conn:
        hb = {r["process_name"]: r for r in conn.execute(
            "SELECT process_name, pid, status, EXTRACT(EPOCH FROM now() - heartbeat_at)::float AS age "
            "FROM process_heartbeat")}
    for s in SPECS:
        info = st.get("processes", {}).get(s.name, {})
        h = hb.get(s.name)
        sys.stdout.write(f"{s.name:16} launcher_pid={info.get('pid')} alive={pid_alive(info.get('pid'))} "
                         f"hb={h['status'] if h else '-'} age={h['age']:.0f}s\n" if h else
                         f"{s.name:16} launcher_pid={info.get('pid')} alive={pid_alive(info.get('pid'))} hb=-\n")
    db.close()
    return 0


def main(argv: list[str]) -> int:
    from pilot.proc import setup_logging
    setup_logging("supervisor")
    if not argv or argv[0] not in ("start", "stop", "status"):
        sys.stderr.write("usage: python -m pilot.ops.supervisor start|stop|status [--only p1,p2,...]\n")
        return 2
    only = argv[argv.index("--only") + 1].split(",") if "--only" in argv else None
    return {"start": lambda: cmd_start(only), "stop": cmd_stop, "status": cmd_status}[argv[0]]()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
