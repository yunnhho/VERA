# Linux(Ubuntu) 판: tools/longrun.py 의 이식본. 배포 시 scripts/linux_apply.sh 가 원본 자리에 덮어쓴다.
"""연속 운영 검수 (설계서 11.4, 12장 안정성·정합성·종단 간 지연).

감독자로 전체 프로세스를 띄우고 duration 동안 interval마다 프로세스별 메모리, DB 크기, 디스크, GPU 메모리를 기록한다.
끝나면 감독자를 멈추고 남은 Job이 끝나기를 기다린 뒤 정합성 지표와 합격 여부를 계산한다.

usage: python -m tools.longrun --hours 2 --interval-min 10 --tag 2h
결과: var/acceptance/longrun_<tag>/ (samples.csv, summary.json, 원시 로그 사본)
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import psutil

from pilot import db
from pilot.config import ROOT, section

PY = sys.executable
TERMINAL = ("DONE", "MISSED", "FAILED_FINAL")


def now() -> datetime:
    return datetime.now(timezone.utc)


def state() -> dict:
    p = Path(section("paths")["locks"]) / "supervisor.state.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def rss_mib(pid: int, field: str = "rss") -> float | None:
    """rss = 상주 메모리, private = USS(프로세스 전용 메모리, 누수 판정용). Linux는 memory_full_info().uss."""
    try:
        p = psutil.Process(pid)
        get = (lambda x: x.memory_full_info().uss) if field == "private" else (lambda x: x.memory_info().rss)
        return sum(get(x) for x in [p, *p.children(recursive=True)]) / 2**20
    except psutil.Error:
        return None


def gpu_used_mib() -> float | None:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout
        return float(out.strip().splitlines()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def dir_mib(path: Path) -> float:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) / 2**20


def sample() -> dict:
    row = {"ts": now().isoformat()}
    for name, info in state().get("processes", {}).items():
        row[f"rss_{name}"] = rss_mib(info["pid"])
        row[f"priv_{name}"] = rss_mib(info["pid"], "private")
    with db.tx() as c:
        row["db_mib"] = c.execute("SELECT pg_database_size(current_database()) / 1048576.0 AS m").fetchone()["m"]
    row["var_mib"] = dir_mib(ROOT / "var" / "images")
    row["disk_free_gib"] = shutil.disk_usage(ROOT).free / 2**30
    row["gpu_used_mib"] = gpu_used_mib()
    row["sys_ram_used_gib"] = psutil.virtual_memory().used / 2**30
    return row


def wait_drain(t0: datetime, timeout_s: int = 300) -> None:
    """감독자 중지 후 남은 Job이 끝났는지 확인 (P2가 멈췄으면 남은 Job은 그대로 보고된다)."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        with db.tx() as c:
            n = c.execute("SELECT count(*) AS n FROM inspection_job WHERE created_at >= %s AND state <> ALL(%s)",
                          (t0, list(TERMINAL))).fetchone()["n"]
        if n == 0:
            return
        time.sleep(5)


def integrity(t0: datetime, t1: datetime, csv_offset: int) -> dict:
    ds = section("line")["live_dataset_id"]
    with db.tx() as c:
        q = lambda sql, *a: c.execute(sql, a).fetchone()  # noqa: E731
        ev = q("""SELECT count(*) AS published,
                         count(j.job_id) AS with_job
                  FROM outbox_event o LEFT JOIN inspection_job j ON j.event_id = o.event_id
                  WHERE o.dataset_id = %s AND o.event_type = 'inspect_arrived'
                    AND o.published_at BETWEEN %s AND %s""", ds, t0, t1)
        states = {r["state"]: r["n"] for r in c.execute(
            "SELECT state, count(*) AS n FROM inspection_job WHERE dataset_id = %s AND created_at BETWEEN %s AND %s "
            "GROUP BY state", (ds, t0, t1))}
        lat = [float(r["ms"]) for r in c.execute(
            """SELECT EXTRACT(EPOCH FROM i.decided_at - j.created_at) * 1000 AS ms
               FROM inspection i JOIN inspection_job j ON j.job_id = i.job_id
               WHERE i.method = 'AI' AND j.created_at BETWEEN %s AND %s""", (t0, t1))]
        dup_final = q("SELECT count(*) AS n FROM (SELECT product_id FROM inspection WHERE is_final "
                      "GROUP BY product_id HAVING count(*) > 1) x")["n"]
        review_wait = q("""SELECT count(*) AS n FROM inspection a WHERE a.method = 'AI' AND a.result = 'REVIEW'
                           AND NOT EXISTS (SELECT 1 FROM inspection f WHERE f.product_id = a.product_id
                                           AND f.is_final)""")["n"]
        sensor_ids = [l.strip() for l in open(Path(section("paths")["logs"]) / "sim_sensor_published.csv",
                                              encoding="utf-8").readlines()[csv_offset:] if l.strip()]
        in_db = q("SELECT count(DISTINCT msg_id) AS n FROM mqtt_message WHERE msg_id = ANY(%s::uuid[])",
                  sensor_ids)["n"]
        quarantined = q("SELECT count(*) AS n FROM message_quarantine WHERE received_ts BETWEEN %s AND %s",
                        t0, t1)["n"]
        conflicts = q("SELECT count(*) AS n FROM mqtt_message_conflict WHERE received_ts BETWEEN %s AND %s",
                      t0, t1)["n"]
    total = sum(states.values())
    span = (t1 - t0).total_seconds()
    return {
        "events_published": ev["published"], "events_with_job": ev["with_job"], "job_states": states,
        "all_terminal": all(s in TERMINAL for s in states),
        "done_ratio": states.get("DONE", 0) / total if total else None,
        "latency_ms": {k: float(np.percentile(lat, p)) for k, p in (("p50", 50), ("p95", 95), ("p99", 99))}
        if lat else None,
        "throughput_per_s": len(lat) / span if span else None,
        "final_dup_products": dup_final, "review_waiting": review_wait,
        "sensor_published_unique": len(set(sensor_ids)), "sensor_in_db": in_db,
        "quarantined": quarantined, "conflicts": conflicts,
    }


def memory_growth(rows: list[dict]) -> dict:
    out = {}
    # private bytes가 있으면 그것으로 판정한다 (working set은 Windows 페이지 회수로 줄어 누수를 가린다)
    prefix = "priv_" if any(k.startswith("priv_") for k in rows[0]) else "rss_"
    for k in [k for k in rows[0] if k.startswith(prefix)]:
        xs = [r[k] for r in rows if r.get(k)]
        if len(xs) >= 2:
            base = xs[min(1, len(xs) - 1)]          # 첫 샘플은 warm-up 중일 수 있어 두 번째를 기준으로
            out[k[len(prefix):]] = {"metric": prefix.rstrip("_"), "start_mib": base, "end_mib": xs[-1], "max_mib": max(xs),
                          "growth_pct": (xs[-1] / base - 1) * 100}
    return out


def abnormal_events(log_path: Path, t0: datetime) -> list[str]:
    if not log_path.exists():
        return []
    stamp = t0.astimezone().strftime("%Y-%m-%d %H:%M:%S")
    return [l.strip() for l in log_path.read_text(encoding="utf-8", errors="replace").splitlines()
            if l[:19] >= stamp and (" 이상: " in l or "CRITICAL" in l or "READY 전에 종료" in l)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, required=True)
    ap.add_argument("--interval-min", type=float, default=10)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--summarize-only", nargs=2, metavar=("START", "END"),
                    help="운영 뒤 요약만 다시 계산 (ISO 시각, 예: 2026-12-10T01:32:53+00:00)")
    a = ap.parse_args()
    out = ROOT / "var" / "acceptance" / f"longrun_{a.tag}"
    out.mkdir(parents=True, exist_ok=True)
    if a.summarize_only:
        t0, t1 = (datetime.fromisoformat(x) for x in a.summarize_only)
        with open(out / "samples.csv", encoding="utf-8") as f:
            rows = [{k: (v if k == "ts" else float(v)) for k, v in r.items() if v != ""} for r in csv.DictReader(f)]
        alive = not abnormal_events(Path(section("paths")["logs"]) / "supervisor.log", t0)
        summarize(out, a.hours, a.tag, t0, t1, alive, rows, offset_at(t0))
        return
    logs = Path(section("paths")["logs"])
    csv_path = logs / "sim_sensor_published.csv"
    csv_offset = len(csv_path.read_text(encoding="utf-8").splitlines()) if csv_path.exists() else 0

    t0 = now()
    sup = subprocess.Popen([PY, "-m", "pilot.ops.supervisor", "start"], cwd=ROOT,
                           stdout=open(out / "supervisor.out", "ab"), stderr=subprocess.STDOUT)
    rows: list[dict] = []
    end = time.monotonic() + a.hours * 3600
    next_sample = time.monotonic() + 120               # 기동·warm-up 2분 뒤 첫 샘플
    with open(out / "samples.csv", "w", newline="", encoding="utf-8") as f:
        writer = None
        while time.monotonic() < end and sup.poll() is None:
            if time.monotonic() >= next_sample:
                r = sample()
                rows.append(r)
                writer = writer or csv.DictWriter(f, fieldnames=list(r), extrasaction="ignore")
                if f.tell() == 0:
                    writer.writeheader()
                writer.writerow(r)
                f.flush()
                next_sample += a.interval_min * 60
            time.sleep(5)
    supervisor_alive = sup.poll() is None
    t1 = now()
    subprocess.run([PY, "-m", "pilot.ops.supervisor", "stop"], cwd=ROOT, timeout=300)
    sup.wait(timeout=120)
    wait_drain(t0)
    subprocess.run([PY, "-m", "pilot.ops.integrity"], cwd=ROOT, timeout=1800)
    summarize(out, a.hours, a.tag, t0, t1, supervisor_alive, rows, csv_offset)


def offset_at(t0: datetime) -> int:
    """sim_sensor_published.csv 에서 t0 이후 발행분이 시작되는 줄 (사후 요약용: DB 수신 시각으로 찾는다)."""
    ids = [l.strip() for l in open(Path(section("paths")["logs"]) / "sim_sensor_published.csv",
                                   encoding="utf-8") if l.strip()]
    with db.tx() as c:
        later = {str(r["msg_id"]) for r in c.execute(
            "SELECT msg_id FROM mqtt_message WHERE msg_id = ANY(%s::uuid[]) AND received_ts >= %s", (ids, t0))}
    return next((i for i, m in enumerate(ids) if m in later), len(ids))


def summarize(out: Path, hours: float, tag: str, t0: datetime, t1: datetime, supervisor_alive: bool,
              rows: list[dict], csv_offset: int) -> None:
    logs = Path(section("paths")["logs"])
    a = argparse.Namespace(hours=hours, tag=tag)
    # 운영 종료(t1) 뒤 처음 실행된 정합성 점검 결과 (파일명 integrity_YYYYmmddTHHMMSS.json, UTC)
    integ_files = [f for f in sorted(logs.glob("integrity_*.json"))
                   if f.stem.split("_")[1] >= t1.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%S")][:1]
    abnormal = abnormal_events(logs / "supervisor.log", t0)
    growth = memory_growth(rows) if rows else {}
    limit = 10.0 if a.hours <= 2 else 20.0
    integ = integrity(t0, t1, csv_offset)
    summary = {
        "tag": a.tag, "start": t0.isoformat(), "end": t1.isoformat(), "hours": a.hours,
        "supervisor_alive_until_end": supervisor_alive, "abnormal_events": abnormal,
        "memory": growth, "memory_limit_pct": limit, "integrity": integ,
        "image_db_check": json.loads(integ_files[0].read_text(encoding="utf-8")) if integ_files else None,
    }
    lat = integ["latency_ms"] or {}
    summary["pass"] = {
        "no_abnormal_termination": supervisor_alive and not abnormal,
        "memory_growth": all(v["growth_pct"] <= limit for v in growth.values()),
        "every_event_has_job": integ["events_published"] == integ["events_with_job"],
        "all_jobs_terminal": integ["all_terminal"],
        "done_ratio_>=0.99": (integ["done_ratio"] or 0) >= 0.99,
        "sensor_no_loss": integ["sensor_published_unique"] == integ["sensor_in_db"],
        "final_dup_0": integ["final_dup_products"] == 0,
        "e2e_p95_<=1000ms": lat.get("p95", 1e9) <= 1000,
        "throughput_>=2_per_s_capacity": None,   # 단일 Worker 처리 능력은 부하 측정(tools.p2_load)에서 본다
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False, default=str), "utf-8")
    for name in ("supervisor.log", "p1_ingestor.out", "p2_vision.out", "p3_batch.out", "sim_production.out"):
        if (logs / name).exists():
            shutil.copy2(logs / name, out / name)
    print(json.dumps(summary["pass"], indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
