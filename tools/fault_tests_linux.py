# Linux(Ubuntu) 판: tools/fault_tests.py 의 이식본. 배포 시 scripts/linux_apply.sh 가 원본 자리에 덮어쓴다.
"""장애 주입 인수 시험 러너 (설계서 12장 장애 주입 표, v1.3/v1.4/v1.5).

usage: python -m tools.fault_tests [--only a,b] [--list] [--start-system]
결과: var/acceptance/faults/results.json (추가 기록), var/acceptance/faults/<name>/ (로그, evidence.json)

전제: 전체 시스템이 `python -m pilot.ops.supervisor start --only p1,sim_sensor,p4,p5` 로 떠 있다
(--start-system 이 이를 대신 한다). P2 와 sim_production 은 시나리오가 직접 띄운다
(fault 플래그가 필요하고, 감독자가 띄운 것과 lock 이 충돌하기 때문). 감독자가 P1 등을 재시작하는 것은 허용되며 evidence 에 기록한다.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from pilot import db, mqttc
from pilot.config import ROOT, section
from pilot.ops import supervisor as sv
from tools.longrun import abnormal_events, now, state

log = logging.getLogger("fault_tests")
PY = sys.executable
OUT = ROOT / "var" / "acceptance" / "faults"
SYSTEM_ONLY = "p1,sim_sensor,p4,p5"
FRESH_S = 30.0
TERMINAL = ("DONE", "MISSED", "FAILED_FINAL")
PG_SERVICE = os.environ.get("PILOT_PG_SERVICE", "postgresql@16-main")  # postgresql.service 는 껍데기라 is-active 가 무의미


# ============================================================ 순수 헬퍼 (DB 불필요)
def read_ids(path: Path, offset: int = 0) -> list[str]:
    """sim_sensor_published.csv 의 offset 줄 이후 msg_id 목록."""
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()[offset:]
    return [x.strip() for x in lines if x.strip()]


def id_diff(published: list[str], stored: set[str]) -> dict:
    """발행 id 와 DB id 비교: 누락, 발행 측 중복(CSV 중복)."""
    uniq = set(published)
    return {"published": len(published), "unique": len(uniq), "published_dups": len(published) - len(uniq),
            "missing": sorted(uniq - stored)}


def append_result(path: Path, res: dict) -> None:
    rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    rows.append(res)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, indent=1, ensure_ascii=False, default=str), encoding="utf-8")


def wait_until(pred: Callable[[], object], timeout: float, step: float = 1.0):
    """pred 가 truthy 를 돌려줄 때까지 기다린다. 시간 초과면 None/False 계열 마지막 값을 돌려준다."""
    end, val = time.monotonic() + timeout, None
    while time.monotonic() < end:
        val = pred()
        if val:
            return val
        time.sleep(step)
    return val


# ============================================================ DB / OS 헬퍼
def q(sql: str, *args) -> list[dict]:
    with db.tx() as c:
        return c.execute(sql, args).fetchall()


def q1(sql: str, *args) -> dict:
    return q(sql, *args)[0]


def live() -> str:
    return section("line")["live_dataset_id"]


def heartbeats() -> dict[str, dict]:
    return {r["process_name"]: r for r in q(
        "SELECT process_name, pid, status, started_at, EXTRACT(EPOCH FROM now() - heartbeat_at)::float AS age "
        "FROM process_heartbeat")}


def hb_ready(name: str, since=None) -> bool:
    r = heartbeats().get(name)
    return bool(r and r["status"] == "READY" and r["age"] < FRESH_S and (since is None or r["started_at"] >= since))


def hb_snapshot() -> dict:
    return {k: {"status": v["status"], "age_s": round(v["age"], 1), "pid": v["pid"]} for k, v in heartbeats().items()}


def systemctl(action: str, service: str, timeout: int = 90) -> str:
    """서비스 제어는 sudoers 에 NOPASSWD 로 허용해 둔다 (docs/리눅스_배포.md)."""
    r = subprocess.run(["sudo", "-n", "systemctl", action, service], capture_output=True, text=True,
                       errors="replace", timeout=timeout)
    return (r.stdout + r.stderr).strip()


def service_active(service: str) -> bool:
    return subprocess.run(["systemctl", "is-active", "--quiet", service]).returncode == 0


def hard_kill(pid: int) -> None:
    sv.kill_tree(pid)


def csv_path() -> Path:
    return Path(section("paths")["logs"]) / "sim_sensor_published.csv"


def csv_len() -> int:
    return len(read_ids(csv_path()))


def stored_ids(ids: list[str]) -> set[str]:
    rows = q("SELECT msg_id::text AS m FROM mqtt_message WHERE msg_id = ANY(%s::uuid[])", list(set(ids)))
    return {r["m"] for r in rows}


# ============================================================ 시나리오 컨텍스트
@dataclass
class Ctx:
    name: str
    evidence: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.dir = OUT / self.name
        self.dir.mkdir(parents=True, exist_ok=True)

    def note(self, msg: str) -> None:
        log.info("[%s] %s", self.name, msg)
        with (self.dir / "log.txt").open("a", encoding="utf-8") as f:
            f.write(f"{now().isoformat()} {msg}\n")

    def result(self, expected: str, observed: dict, ok: bool) -> dict:
        return {"name": self.name, "expected": expected, "observed": observed, "pass": bool(ok),
                "evidence": self.evidence}


def need_supervisor() -> None:
    if not sv.pid_alive(state().get("supervisor_pid")):
        raise RuntimeError("전제 위반: 감독자가 실행 중이 아니다 (--start-system 사용)")
    if not (hb_ready("p1_ingestor") and hb_ready("sim_sensor")):
        raise RuntimeError("전제 위반: p1_ingestor/sim_sensor 가 READY 가 아니다")


def need_no_sim() -> None:
    if hb_ready("sim_production"):
        raise RuntimeError("전제 위반: sim_production 이 이미 실행 중 (감독자 --only 에서 제외해야 한다)")


# ------------------------------------------------------------ P2 (러너 소유)
class P2Handle:
    proc: subprocess.Popen | None = None

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self, delay: float = 0.0, timeout: float = 150.0) -> None:
        self.stop()
        t = now()
        cmd = [PY, "-m", "pilot.vision.worker"] + (["--fault-capture-delay", str(delay)] if delay else [])
        OUT.mkdir(parents=True, exist_ok=True)
        self.proc = subprocess.Popen(cmd, cwd=ROOT, stdout=open(OUT / "p2.out", "ab"), stderr=subprocess.STDOUT,
                                     start_new_session=True)
        if not wait_until(lambda: hb_ready("p2_vision", t), timeout):
            raise RuntimeError("P2 가 READY 가 되지 않았다 (OUT/p2.out 확인)")

    def kill(self) -> None:
        if self.proc is not None:
            hard_kill(self.proc.pid)
            self.proc.wait(timeout=10)

    def stop(self) -> None:
        if self.alive():
            sv.stop_tree(self.proc.pid)
        self.proc = None


P2 = P2Handle()


def ensure_p2(delay: float = 0.0) -> None:
    """delay==0: 러너 소유 P2 또는 외부 P2 재사용. delay>0: 러너가 fault 플래그로 새로 띄운다."""
    if delay:
        if hb_ready("p2_vision") and not P2.alive():
            raise RuntimeError("전제 위반: P2 가 외부(감독자)에서 실행 중이라 --fault-capture-delay 로 못 띄운다")
        P2.start(delay)
    elif not hb_ready("p2_vision"):
        P2.start()


# ------------------------------------------------------------ 생산 시뮬레이터
def prod(c: Ctx, tag: str, args: list[str]) -> subprocess.Popen:
    f = open(c.dir / f"production_{tag}.out", "ab")
    c.note(f"production {' '.join(args)}")
    return subprocess.Popen([PY, "-m", "pilot.sim.production", *args], cwd=ROOT, stdout=f,
                            stderr=subprocess.STDOUT, start_new_session=True)


def prod_wait(p: subprocess.Popen, timeout: float) -> int:
    try:
        return p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        hard_kill(p.pid)
        raise RuntimeError(f"production 이 {timeout}s 안에 끝나지 않아 강제 종료") from None


def event_dups(t0) -> int:
    return q1("SELECT count(*) AS n FROM (SELECT aggregate_id, event_type, payload->>'step_no' FROM outbox_event "
              "WHERE dataset_id=%s AND created_at>=%s GROUP BY 1,2,3 HAVING count(*)>1) x", live(), t0)["n"]


def inspect_without_job(t0) -> dict:
    return q1("SELECT count(*) AS total, count(*) FILTER (WHERE j.job_id IS NULL) AS missing "
              "FROM outbox_event o LEFT JOIN inspection_job j ON j.event_id = o.event_id "
              "WHERE o.event_type='inspect_arrived' AND o.dataset_id=%s AND o.created_at>=%s", live(), t0)


def jobs_since(t0) -> list[dict]:
    return q("SELECT job_id, event_id::text AS event_id, state, error_code, attempt_no FROM inspection_job "
             "WHERE dataset_id=%s AND created_at>=%s ORDER BY job_id", live(), t0)


def all_terminal(t0, timeout: float) -> bool:
    return bool(wait_until(lambda: all(j["state"] in TERMINAL for j in jobs_since(t0)), timeout, 2))


# ------------------------------------------------------------ 센서 적재 비교 (3·4·5번 공통)
def drain_compare(c: Ctx, offset: int, timeout: float) -> dict:
    """offset 이후 발행(PUBACK)된 msg_id 가 모두 DB 에 들어올 때까지 기다린 뒤 누락·충돌을 계산한다."""
    def all_stored() -> bool:
        ids = read_ids(csv_path(), offset)
        return not id_diff(ids, stored_ids(ids))["missing"]
    wait_until(all_stored, timeout, 3)
    ids = read_ids(csv_path(), offset)
    d = id_diff(ids, stored_ids(ids))
    d["conflicts"] = q1("SELECT count(*) AS n FROM mqtt_message_conflict WHERE msg_id = ANY(%s::uuid[])",
                        list(set(ids)))["n"]
    c.evidence["sensor"] = {**d, "missing": d["missing"][:20]}
    return d


def sensor_ok(d: dict) -> bool:
    return d["published"] > 0 and not d["missing"] and d["conflicts"] == 0 and d["published_dups"] == 0


# ============================================================ 시나리오
def sc_sim_kill_after_commit(c: Ctx) -> dict:
    """시뮬레이터를 DB 커밋 직후 강제 종료 -> 재시작 후 Outbox 재발행, 누락 0 (v1.3 1행)."""
    ensure_p2(); need_no_sim()
    t0, n = now(), 8
    rc1 = prod_wait(prod(c, "kill", ["--fault-kill-after-commit", "--count", str(n), "--interval", "1"]), 90)
    c.note(f"1차 종료 코드 {rc1}")
    rc2 = prod_wait(prod(c, "restart", ["--count", str(n), "--interval", "1"]), 150)
    wait_until(lambda: inspect_without_job(t0)["missing"] == 0, 60, 2)
    o = {"exit_code_fault_run": rc1, "exit_code_restart": rc2,
         "unpublished_outbox": q1("SELECT count(*) AS n FROM outbox_event WHERE published_at IS NULL AND dataset_id=%s",
                                  live())["n"],
         "in_progress_live": q1("SELECT count(*) AS n FROM product_process pp JOIN product p USING (product_id) "
                                "WHERE p.dataset_id=%s AND pp.status='IN_PROGRESS'", live())["n"],
         "duplicate_events": event_dups(t0), "inspect_events": inspect_without_job(t0)}
    ok = (rc1 == 137 and rc2 == 0 and o["unpublished_outbox"] == 0 and o["in_progress_live"] == 0
          and o["duplicate_events"] == 0 and o["inspect_events"]["missing"] == 0 and o["inspect_events"]["total"] > 0)
    return c.result("kill exit 137, 재시작 후 미발행 0, IN_PROGRESS 0, 이벤트 중복 0, 모든 inspect_arrived 에 Job", o, ok)


def sc_sim_kill_mid_process(c: Ctx) -> dict:
    """공정 진행 중 강제 종료 후 재기동 -> 남은 IN_PROGRESS 0, 이벤트 중복 0 (v1.5)."""
    need_no_sim()
    t0 = now()
    p = prod(c, "run", ["--count", "6", "--interval", "2"])
    started = wait_until(lambda: q1("SELECT count(*) AS n FROM product_process WHERE status='IN_PROGRESS' "
                                    "AND in_ts>=%s", t0)["n"] > 0, 40, 0.5)
    time.sleep(1)
    hard_kill(p.pid)
    p.wait(timeout=10)
    left = q1("SELECT count(*) AS n FROM product_process pp JOIN product p USING (product_id) "
              "WHERE p.dataset_id=%s AND pp.status='IN_PROGRESS'", live())["n"]
    rc = prod_wait(prod(c, "restart", ["--count", "1", "--interval", "1"]), 150)
    o = {"in_progress_at_kill": left, "restart_exit": rc,
         "in_progress_after": q1("SELECT count(*) AS n FROM product_process pp JOIN product p USING (product_id) "
                                 "WHERE p.dataset_id=%s AND pp.status='IN_PROGRESS'", live())["n"],
         "resumed_rows": q1("SELECT count(*) AS n FROM product_process WHERE resume_count>0 AND in_ts>=%s", t0)["n"],
         "duplicate_events": event_dups(t0)}
    ok = bool(started) and left > 0 and rc == 0 and o["in_progress_after"] == 0 and o["resumed_rows"] > 0 \
        and o["duplicate_events"] == 0
    return c.result("kill 시점 IN_PROGRESS>0, 재기동 후 0, resume_count>0 행 존재, 이벤트 중복 0", o, ok)


def sc_p1_kill(c: Ctx) -> dict:
    """P1 강제 종료 후 재시작 -> 센서 메시지 누락 0, 중복 적재 0 (v1.3 2행)."""
    need_supervisor()
    offset, pid, t_kill = csv_len(), heartbeats()["p1_ingestor"]["pid"], now()
    hard_kill(pid)
    c.note(f"P1 pid={pid} kill")
    t_up = wait_until(lambda: hb_ready("p1_ingestor", t_kill), 90, 1)
    gap = (now() - t_kill).total_seconds()
    time.sleep(15)
    d = drain_compare(c, offset, 90)
    c.evidence["supervisor_events"] = abnormal_events(Path(section("paths")["logs"]) / "supervisor.log", t_kill)
    o = {"p1_restarted": bool(t_up), "gap_s": round(gap, 1), **{k: d[k] for k in ("published", "published_dups",
         "conflicts")}, "missing": len(d["missing"])}
    return c.result("P1 재시작(감독자), 창 안 발행 msg_id 누락 0, conflict 0", o, bool(t_up) and sensor_ok(d))


def sc_broker_restart(c: Ctx) -> dict:
    """브로커 재시작 -> 영속 세션 메시지 유지, 발행 id 누락 0 (v1.3 4행)."""
    need_supervisor()
    offset, t0 = csv_len(), now()
    try:
        c.evidence["restart_output"] = systemctl("restart", "mosquitto")
    finally:
        if not service_active("mosquitto"):
            systemctl("start", "mosquitto")
    port_ok = wait_until(lambda: sv.port_open(section("mqtt")["host"], section("mqtt")["port"]), 30, 1)
    time.sleep(25)
    d = drain_compare(c, offset, 90)
    c.evidence["supervisor_events"] = abnormal_events(Path(section("paths")["logs"]) / "supervisor.log", t0)
    o = {"broker_up": bool(port_ok), "heartbeats": hb_snapshot(), "published": d["published"],
         "missing": len(d["missing"]), "conflicts": d["conflicts"], "published_dups": d["published_dups"]}
    ok = bool(port_ok) and sensor_ok(d) and hb_ready("p1_ingestor") and hb_ready("sim_sensor")
    return c.result("브로커 복귀 후 P1/센서 READY, 발행 id 누락 0 (outage 중 실패 발행은 CSV 미기록)", o, ok)


def sc_db_outage_30s(c: Ctx) -> dict:
    """DB 30초 중단 -> ACK 보류 후 재전달, 적재 누락 0 (v1.3 5행)."""
    need_supervisor()
    offset, t0 = csv_len(), now()
    db.close()
    try:
        c.evidence["stop"] = systemctl("stop", PG_SERVICE)
        time.sleep(30)
    finally:
        c.evidence["start"] = systemctl("start", PG_SERVICE)
    def db_up() -> bool:
        try:
            return q1("SELECT 1 AS x")["x"] == 1
        except Exception:
            db.close()
            return False
    up = wait_until(db_up, 60, 2)
    if not up:
        raise RuntimeError("DB 가 60s 안에 복구되지 않았다")
    time.sleep(20)
    d = drain_compare(c, offset, 100)
    c.evidence["supervisor_events"] = abnormal_events(Path(section("paths")["logs"]) / "supervisor.log", t0)
    hb = wait_until(lambda: hb_ready("p1_ingestor") and hb_ready("sim_sensor"), 60, 2)
    o = {"heartbeats": hb_snapshot(), "supervisor_alive": sv.pid_alive(state().get("supervisor_pid")),
         "published": d["published"], "missing": len(d["missing"]), "conflicts": d["conflicts"],
         "supervisor_events": len(c.evidence["supervisor_events"])}
    return c.result("DB 복구 후 발행 id 전부 적재(누락 0), P1/센서 READY 복귀, 감독자 생존", o,
                    sensor_ok(d) and bool(hb) and o["supervisor_alive"])


def sc_camera_disconnect(c: Ctx) -> dict:
    """카메라 폴더 분리 -> CAM_DISCONNECTED 기록, 다른 프로세스 영향 없음, 복구 후 DONE (v1.3 6행)."""
    need_supervisor(); ensure_p2(); need_no_sim()
    folder = Path(section("vision")["camera_folder"])
    away = folder.with_name(folder.name + ".away")
    if away.exists() or not folder.is_dir():
        raise RuntimeError(f"전제 위반: {folder} 없음 또는 {away} 가 이미 있음")
    t0 = now()
    folder.rename(away)
    try:
        prod_wait(prod(c, "disc", ["--count", "5", "--interval", "2"]), 120)
        hb_during = hb_snapshot()
        all_terminal(t0, 60)
    finally:
        if away.exists():
            away.rename(folder)
    t1 = now()
    win = jobs_since(t0)
    cam_jobs = q1("SELECT count(DISTINCT job_id) AS n FROM inspection_job_event WHERE error_code='CAM_DISCONNECTED' "
                  "AND job_id = ANY(%s)", [j["job_id"] for j in win])["n"] if win else 0
    msgs = q1("SELECT count(*) AS n FROM mqtt_message WHERE received_ts>=%s", t0)["n"]
    rc = prod_wait(prod(c, "after", ["--count", "3", "--interval", "2"]), 120)
    all_terminal(t1, 60)
    after = jobs_since(t1)
    c.evidence.update(window_jobs=win, after_jobs=after, hb_during=hb_during)
    others = all(hb_during.get(n, {}).get("status") == "READY" and hb_during[n]["age_s"] < FRESH_S
                 for n in ("p1_ingestor", "sim_sensor", "p2_vision"))
    o = {"window_jobs": len(win), "window_jobs_with_CAM_DISCONNECTED": cam_jobs, "other_processes_fresh": others,
         "p1_messages_during_window": msgs, "after_exit": rc,
         "after_states": {s: sum(1 for j in after if j["state"] == s) for s in {j["state"] for j in after}}}
    ok = cam_jobs > 0 and others and msgs > 0 and after and all(j["state"] == "DONE" for j in after)
    return c.result("window Job 에 CAM_DISCONNECTED 기록, P1/센서/P2 heartbeat 정상, 복구 후 Job 전부 DONE", o, bool(ok))


def sc_late_inspect(c: Ctx) -> dict:
    """dwell 종료 뒤 도착 지연 주입 -> 해당 Job MISSED + DWELL_EXPIRED 100% (v1.4 3행)."""
    ensure_p2(); need_no_sim()
    t0 = now()
    prod_wait(prod(c, "late", ["--fault-late-inspect", "--count", "9", "--interval", "2"]), 150)
    late = q("SELECT o.event_id::text AS e FROM outbox_event o WHERE o.event_type='inspect_arrived' AND o.dataset_id=%s "
             "AND o.created_at>=%s AND (o.payload->>'dwell_end_ts')::timestamptz < (o.payload->>'ts')::timestamptz",
             live(), t0)
    ids = [r["e"] for r in late]
    wait_until(lambda: all(j["state"] in TERMINAL for j in jobs_since(t0)) and
               len([j for j in jobs_since(t0) if j["event_id"] in ids]) == len(ids), 90, 2)
    jobs = {j["event_id"]: j for j in jobs_since(t0)}
    missed = [e for e in ids if e in jobs and jobs[e]["state"] == "MISSED" and jobs[e]["error_code"] == "DWELL_EXPIRED"]
    if ids:
        ev = q("SELECT DISTINCT j.event_id::text AS e FROM inspection_job_event v JOIN inspection_job j USING (job_id) "
               "WHERE v.to_state='MISSED' AND v.error_code='DWELL_EXPIRED' AND j.event_id = ANY(%s::uuid[])", ids)
        c.evidence["missed_events_in_job_event"] = len(ev)
    o = {"late_events": len(ids), "missed_dwell_expired": len(missed)}
    return c.result("지연 주입 inspect_arrived 전부 MISSED/DWELL_EXPIRED (100%)", o, bool(ids) and len(missed) == len(ids))


def sc_duplicate_event(c: Ctx) -> dict:
    """이미 발행된 inspect_arrived 를 같은 event_id 로 재발행 -> Job 1건 (v1.3 9행)."""
    ensure_p2()
    row = q("SELECT o.event_id::text AS e, o.topic, o.payload FROM outbox_event o JOIN inspection_job j "
            "ON j.event_id=o.event_id WHERE o.event_type='inspect_arrived' AND o.dataset_id=%s AND "
            "o.published_at IS NOT NULL ORDER BY o.created_at DESC LIMIT 1", live())
    if not row:
        raise RuntimeError("전제 위반: Job 이 있는 inspect_arrived 이벤트가 없다 (먼저 production 실행)")
    r = row[0]
    logf = Path(section("paths")["logs"]) / "p2_vision.log"
    dups0 = logf.read_text(encoding="utf-8", errors="replace").count("-> DUP") if logf.exists() else 0
    cli = mqttc.make_client(f"fault_dup_{uuid.uuid4().hex[:6]}")
    mqttc.connect(cli, clean_start=True)
    cli.loop_start()
    try:
        for _ in range(2):
            info = cli.publish(r["topic"], json.dumps(r["payload"]), qos=1)
            info.wait_for_publish(timeout=10)
    finally:
        cli.loop_stop()
        cli.disconnect()
    def dup_logged() -> int:
        n = logf.read_text(encoding="utf-8", errors="replace").count("-> DUP") if logf.exists() else 0
        return n - dups0
    seen = wait_until(lambda: dup_logged() >= 1, 20, 1)
    jobs = q1("SELECT count(*) AS n FROM inspection_job WHERE event_id=%s::uuid", r["e"])["n"]
    o = {"event_id": r["e"], "jobs_for_event": jobs, "p2_dup_log_delta": dup_logged()}
    return c.result("같은 event_id 재발행 2회 후에도 Job 1건, P2 가 DUP 으로 처리", o, jobs == 1 and bool(seen))


def sc_image_tamper(c: Ctx) -> dict:
    """확정 이미지 삭제·변조 -> 점검 Job 이 MISSING/CORRUPT 표시, v_training_label 에서 제외 (v1.4 4행)."""
    cands = q("""SELECT i.inspection_id, i.product_id, i.image_path FROM inspection i
                 JOIN v_training_label t ON t.product_id = i.product_id AND t.cutoff_ts = i.captured_at
                 JOIN inspection_job j ON j.job_id = i.job_id
                 WHERE i.method='AI' AND i.dataset_id=%s AND j.state='DONE' AND (j.lease_until IS NULL OR j.lease_until < now())
                   AND NOT EXISTS (SELECT 1 FROM image_check k WHERE k.inspection_id=i.inspection_id AND k.status<>'OK')
                 ORDER BY i.captured_at DESC LIMIT 30""", live())
    cands = [r for r in cands if Path(r["image_path"]).is_file()]
    if len({r["product_id"] for r in cands}) < 2:
        raise RuntimeError("전제 위반: 학습 라벨 대상이며 파일이 있는 최근 LIVE 검사가 2건 미만")
    gone, bad = cands[0], next(r for r in cands if r["product_id"] != cands[0]["product_id"])
    c.evidence["targets"] = {"deleted": gone, "modified": bad}
    Path(gone["image_path"]).unlink()
    with open(bad["image_path"], "ab") as f:
        f.write(b"TAMPER")
    rc = 1
    for attempt in range(2):                      # 다른 integrity 가 돌고 있으면 한 번 더
        r = subprocess.run([PY, "-m", "pilot.ops.integrity"], cwd=ROOT, capture_output=True, text=True, errors="replace", timeout=170)
        (c.dir / f"integrity_{attempt}.txt").write_text(r.stdout + r.stderr, encoding="utf-8")
        rc = r.returncode
        st = {x["inspection_id"]: x["status"] for x in q(
            "SELECT inspection_id, status FROM v_image_status WHERE inspection_id = ANY(%s)",
            [gone["inspection_id"], bad["inspection_id"]])}
        if st.get(gone["inspection_id"]) == "MISSING" and st.get(bad["inspection_id"]) == "CORRUPT":
            break
        time.sleep(20)
    in_view = [r["product_id"] for r in q("SELECT product_id FROM v_training_label WHERE product_id = ANY(%s)",
                                          [gone["product_id"], bad["product_id"]])]
    o = {"integrity_exit": rc, "deleted_status": st.get(gone["inspection_id"]),
         "modified_status": st.get(bad["inspection_id"]), "still_in_training_label": in_view}
    ok = o["deleted_status"] == "MISSING" and o["modified_status"] == "CORRUPT" and not in_view
    return c.result("삭제 -> MISSING, 변조 -> CORRUPT, 두 제품 모두 v_training_label 제외", o, ok)


def sc_p2_kill_during_capture(c: Ctx) -> dict:
    """P2 를 캡처 중 강제 종료 -> lease 만료 후 DONE/MISSED, 이전 시도의 쓰기 없음 (v1.3 3행)."""
    need_no_sim()
    ensure_p2(delay=4.0)                          # grab 4s 지연 (< timeout 5s) -> CAPTURING 이 4s 유지
    t0 = now()
    p = prod(c, "cap", ["--count", "2", "--interval", "1"])
    try:
        job = wait_until(lambda: q("SELECT job_id FROM inspection_job WHERE dataset_id=%s AND created_at>=%s AND "
                                   "state='CAPTURING' ORDER BY job_id LIMIT 1", live(), t0), 60, 0.3)
        if not job:
            raise RuntimeError("CAPTURING Job 을 관찰하지 못했다")
        jid = job[0]["job_id"]
        t_kill = now()
        P2.kill()
        c.note(f"P2 kill job={jid}")
        prod_wait(p, 90)
    finally:
        if p.poll() is None:
            hard_kill(p.pid)
    P2.start()                                     # 정상(지연 없음) 재기동
    final = wait_until(lambda: (r := q1("SELECT state FROM inspection_job WHERE job_id=%s", jid))["state"]
                       in TERMINAL and r["state"], 120, 2)
    ev = q("SELECT from_state, to_state, attempt_no, error_code, occurred_at FROM inspection_job_event "
           "WHERE job_id=%s ORDER BY event_seq", jid)
    c.evidence["job_events"] = ev
    old_late = [e for e in ev if e["attempt_no"] == 1 and e["occurred_at"] > t_kill]
    o = {"job_id": jid, "final_state": final, "max_attempt_no": max((e["attempt_no"] for e in ev), default=0),
         "attempt1_events_after_kill": len(old_late)}
    ok = final in ("DONE", "MISSED") and o["max_attempt_no"] >= 2 and not old_late
    return c.result("lease 만료 후 재 Claim(attempt_no 증가)되어 DONE/MISSED, 이전 시도 쓰기 없음", o, bool(ok))


SCENARIOS: dict[str, Callable[[Ctx], dict]] = {f.__name__[3:]: f for f in (
    sc_sim_kill_after_commit, sc_sim_kill_mid_process, sc_p1_kill, sc_broker_restart, sc_db_outage_30s,
    sc_camera_disconnect, sc_late_inspect, sc_duplicate_event, sc_image_tamper, sc_p2_kill_during_capture)}


# ============================================================ 실행
def run_one(name: str) -> dict:
    c = Ctx(name)
    t0 = time.monotonic()
    try:
        res = SCENARIOS[name](c)
    except Exception as e:  # 전제 위반 포함: 실패로 기록하고 다음 시나리오로 간다
        log.exception("%s 실패", name)
        res = c.result("(시나리오 실행)", {"error": f"{type(e).__name__}: {e}"}, False)
    res["duration_s"] = round(time.monotonic() - t0, 1)
    res["finished_at"] = now().isoformat()
    (c.dir / "evidence.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    append_result(OUT / "results.json", res)
    return res


def start_system(only: str) -> subprocess.Popen:
    OUT.mkdir(parents=True, exist_ok=True)
    launched = now()   # 이전 실행이 남긴 heartbeat 행으로 READY 오판하지 않도록 기동 이후 것만 인정
    p = subprocess.Popen([PY, "-m", "pilot.ops.supervisor", "start", "--only", only], cwd=ROOT,
                         stdout=open(OUT / "supervisor.out", "ab"), stderr=subprocess.STDOUT)
    names = [sv.ALIASES.get(n, n) for n in only.split(",")]
    http = {s.name: s.health_url for s in sv.SPECS if s.health_url}
    def ready() -> bool:
        if p.poll() is not None:
            raise RuntimeError(f"감독자가 종료됨 (exit {p.returncode})")
        return all(sv.http_ok(http[n]) if n in http else hb_ready(n, launched) for n in names)
    if not wait_until(ready, 240, 3):
        stop_system(p)
        raise RuntimeError("시스템이 240s 안에 READY 가 되지 않았다")
    return p


def stop_system(p: subprocess.Popen) -> None:
    subprocess.run([PY, "-m", "pilot.ops.supervisor", "stop"], cwd=ROOT, timeout=200)
    try:
        p.wait(timeout=60)
    except subprocess.TimeoutExpired:
        hard_kill(p.pid)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tools.fault_tests")
    ap.add_argument("--only", help="쉼표로 구분한 시나리오 이름")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--start-system", action="store_true", help="감독자를 백그라운드로 띄우고 끝나면 멈춘다")
    ap.add_argument("--system-only", default=SYSTEM_ONLY, help=f"--start-system 의 감독자 --only (기본 {SYSTEM_ONLY})")
    a = ap.parse_args(argv)
    if a.list:
        for n, f in SCENARIOS.items():
            sys.stdout.write(f"{n:28} {(f.__doc__ or '').strip()}\n")
        return 0
    names = a.only.split(",") if a.only else list(SCENARIOS)
    if bad := [n for n in names if n not in SCENARIOS]:
        sys.stderr.write(f"알 수 없는 시나리오: {bad}\n")
        return 2
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    sup = start_system(a.system_only) if a.start_system else None
    results = []
    try:
        for n in names:
            r = run_one(n)
            results.append(r)
            log.info("%s -> %s", n, "PASS" if r["pass"] else "FAIL")
    finally:
        P2.stop()
        if sup is not None:
            stop_system(sup)
        db.close()
    sys.stdout.write(json.dumps({r["name"]: r["pass"] for r in results}, indent=1) + "\n")
    return 0 if all(r["pass"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
