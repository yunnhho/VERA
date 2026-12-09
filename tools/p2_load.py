"""P2 단일 Worker 처리 능력 측정 (12장 성능: 초당 2장 이상, 큐 대기 포함).

제품을 짧은 간격으로 몰아 넣어 P2 큐를 포화시키고, AI 판정 커밋 속도 = (n-1) / (마지막 - 첫 decided_at) 를 본다.
usage: python -m tools.p2_load [--count 300] [--interval 0.05]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys

from pilot import db
from pilot.config import ROOT
from tools.fault_tests import PY, start_system, stop_system, wait_until
from tools.longrun import TERMINAL, now

OUT = ROOT / "var" / "acceptance" / "p2_load"
MIN_PER_S = 2.0


def measure(t0) -> dict:
    with db.tx() as c:
        states = {r["state"]: r["n"] for r in c.execute(
            "SELECT state, count(*) AS n FROM inspection_job WHERE created_at >= %s GROUP BY state", (t0,))}
        r = c.execute("""SELECT count(*) AS n, min(i.decided_at) AS a, max(i.decided_at) AS b
                         FROM inspection i JOIN inspection_job j ON j.job_id = i.job_id
                         WHERE i.method = 'AI' AND j.created_at >= %s""", (t0,)).fetchone()
    span = (r["b"] - r["a"]).total_seconds() if r["n"] > 1 else 0
    rate = (r["n"] - 1) / span if span else None
    return {"job_states": states, "ai_inspections": r["n"], "span_s": span, "per_s": rate,
            "pass": rate is not None and rate >= MIN_PER_S}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=300)
    ap.add_argument("--interval", type=float, default=0.05)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    sup = start_system("p1,p2")
    try:
        t0 = now()
        subprocess.run([PY, "-m", "pilot.sim.production", "--count", str(a.count), "--interval", str(a.interval)],
                       cwd=ROOT, check=True, timeout=3600)

        def drained() -> bool:
            m = measure(t0)
            return sum(m["job_states"].values()) >= a.count and all(s in TERMINAL for s in m["job_states"])
        wait_until(drained, 1800, 10)
        res = {"count": a.count, "interval_s": a.interval, **measure(t0)}
    finally:
        stop_system(sup)
    (OUT / "summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
