"""실시간 센서 시뮬레이터. metric_catalog 주기마다 환경/공정 메시지를 QoS 1로 발행한다.

실행: python -m pilot.sim.sensor [--dataset LIVE] [--period-scale 1.0] [--inject-late S] [--inject-dup N]
PUBACK을 받은 고유 msg_id를 var/logs/sim_sensor_published.csv에 한 줄씩 남긴다 (검수: 발행 수 == DB 수).
"""
from __future__ import annotations

import argparse
import heapq
import json
import logging
import random
import threading
import uuid
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

from pilot import db, mqttc
from pilot.config import section
from pilot.proc import ProcessGuard, setup_logging, utcnow
from pilot.sim import profile as pf

log = logging.getLogger("sim_sensor")
LATE_EVERY = 10     # --inject-late: 이 개수마다 1건의 ts를 과거로


def build_plan(periods: dict[str, float], scale: float) -> list[tuple[float, str, str, tuple]]:
    """(period_s, equipment, category, metrics). 같은 주기의 env 항목은 한 메시지로 묶는다."""
    plan = []
    by_period = defaultdict(list)
    for m in pf.ENV_METRICS:
        by_period[periods[m]].append(m)
    for eq in pf.EQUIPMENT:
        for period, ms in by_period.items():
            plan.append((period * scale, eq, "env", tuple(ms)))
        if eq in pf.PROCESS_PARAM:
            name = pf.PROCESS_PARAM[eq][0]
            plan.append((periods[name] * scale, eq, "process", (name,)))
    return plan


def make_payload(eq: str, category: str, metrics: tuple, ts) -> dict:
    out = {}
    for m in metrics:
        if category == "env":
            p = pf.ENV[m]
            out[m] = round(random.gauss(pf.env_mean(m, ts.hour + ts.minute / 60), p.sd), 3)
        else:
            _, setv, sd = pf.PROCESS_PARAM[eq]
            out[m] = {"set": setv, "actual": round(random.gauss(setv, sd), 3)}
    return {"msg_id": str(uuid.uuid4()), "ts": ts.isoformat(), "metrics": out}


class Publisher:
    def __init__(self, dataset: str, csv_path: Path):
        self.ds = dataset
        self.client = mqttc.make_client("sim_sensor")
        self.lock = threading.Lock()
        self.pending: dict[int, str] = {}
        self.csv = csv_path.open("a", encoding="utf-8")
        self.client.on_publish = self._on_publish

    def start(self) -> None:
        mqttc.connect(self.client, clean_start=False)
        self.client.loop_start()

    def stop(self) -> None:
        self.client.loop_stop()
        self.client.disconnect()
        self.csv.close()

    def _on_publish(self, _c, _u, mid, _rc, _p) -> None:
        with self.lock:
            msg_id = self.pending.pop(mid, None)
            if msg_id:
                self.csv.write(msg_id + "\n")
                self.csv.flush()

    def send(self, eq: str, category: str, payload: dict, count: bool = True) -> None:
        topic = pf.metric_topic(self.ds, eq, category)
        with self.lock:
            info = self.client.publish(topic, json.dumps(payload), qos=1)
            if count:
                self.pending[info.mid] = payload["msg_id"]


def run(pub: Publisher, plan, g: ProcessGuard, inject_late: float, inject_dup: int) -> None:
    now0 = utcnow()
    heap = [(now0 + timedelta(seconds=random.uniform(0, p)), i) for i, (p, *_r) in enumerate(plan)]
    heapq.heapify(heap)
    sent = 0
    while not g.stop.is_set():
        due, i = heap[0]
        wait = (due - utcnow()).total_seconds()
        if wait > 0:
            g.stop.wait(min(wait, 0.5))
            continue
        heapq.heapreplace(heap, (due + timedelta(seconds=plan[i][0]), i))
        period, eq, cat, metrics = plan[i]
        ts = utcnow()
        sent += 1
        if inject_late and sent % LATE_EVERY == 0:
            ts -= timedelta(seconds=inject_late)
        payload = make_payload(eq, cat, metrics, ts)
        pub.send(eq, cat, payload)
        if inject_dup and sent % inject_dup == 0:
            pub.send(eq, cat, payload, count=False)                       # 같은 hash 중복
            if (sent // inject_dup) % 2 == 0:                              # 같은 msg_id, 다른 내용
                bad = json.loads(json.dumps(payload))
                bad["metrics"] = {k: (v + 0.001 if isinstance(v, float) else {**v, "actual": v["actual"] + 0.001})
                                  for k, v in bad["metrics"].items()}
                pub.send(eq, cat, bad, count=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=section("line")["live_dataset_id"])
    ap.add_argument("--period-scale", type=float, default=1.0)
    ap.add_argument("--inject-late", type=float, default=0.0, help="일부 메시지 ts를 N초 과거로")
    ap.add_argument("--inject-dup", type=int, default=0, help="N건마다 중복·충돌 메시지 추가")
    args = ap.parse_args()
    setup_logging("sim_sensor")
    with db.tx() as conn:
        periods = {r["metric"]: float(r["sample_period_s"])
                   for r in conn.execute("SELECT metric, sample_period_s FROM metric_catalog")}
    plan = build_plan(periods, args.period_scale)
    with ProcessGuard("sim_sensor") as g:
        pub = Publisher(args.dataset, Path(section("paths")["logs"]) / "sim_sensor_published.csv")
        pub.start()
        g.ready()
        try:
            run(pub, plan, g, args.inject_late, args.inject_dup)
        finally:
            pub.stop()


if __name__ == "__main__":
    main()
