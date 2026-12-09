"""생산 시뮬레이터 (설계서 3장, 4.1). 상태 변경마다 product/product_process/outbox_event를 한 트랜잭션으로 커밋하고,
같은 프로세스의 발행 스레드가 미발행 Outbox를 QoS 1로 발행한다.

실행: python -m pilot.sim.production [--count N] [--interval S] [--fault-kill-after-commit] [--fault-late-inspect]
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import random
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from psycopg.types.json import Jsonb

from pilot import db, mqttc
from pilot.config import section
from pilot.proc import ProcessGuard, setup_logging, utcnow
from pilot.sim import profile as pf

LOT_SIZE = 50
TICK_S = 0.1
KILL_AFTER_COMMITS = 6          # --fault-kill-after-commit: 이 번째 커밋 직후 os._exit
LATE_EVERY = 3                  # --fault-late-inspect: 검사 이벤트 3건 중 1건
LATE_SHIFT_S = 5
PUBLISH_TIMEOUT_S = 10
BATCH = 50
log = logging.getLogger("sim_production")


@dataclass(frozen=True)
class Active:
    product_id: str
    step_no: int
    equipment_id: str
    ends_at: datetime


# ------------------------------------------------------------ 이벤트 (순수)
def build_event(dataset: str, event_type: str, product_id: str, ts: datetime, **extra) -> dict:
    return {"event_id": str(uuid.uuid4()), "product_id": product_id, "dataset_id": dataset,
            "event_type": event_type, "ts": ts.isoformat(), **extra}


def insert_outbox(conn, ev: dict) -> None:
    conn.execute(
        "INSERT INTO outbox_event (event_id, aggregate_id, dataset_id, event_type, topic, payload, created_at) "
        "VALUES (%s,%s,%s,%s,%s,%s, clock_timestamp())",
        (ev["event_id"], ev["product_id"], ev["dataset_id"], ev["event_type"],
         pf.product_topic(ev["dataset_id"], ev["event_type"]), Jsonb(ev)))


class Sim:
    def __init__(self, dataset: str, kill_after_commit: bool, late_inspect: bool):
        self.ds, self.kill, self.late = dataset, kill_after_commit, late_inspect
        self.commits = 0
        self.inspects = 0
        self.lot_id: str | None = None
        self.lot_count = 0
        self.lot_seq = 0

    def committed(self) -> None:
        self.commits += 1
        if self.kill and self.commits >= KILL_AFTER_COMMITS:
            log.warning("fault: 커밋 직후 강제 종료")
            os._exit(137)

    # -- 한 단계 투입 (product_process + step_in [+ inspect_arrived])
    def _enter_step(self, conn, pid: str, step: int, now: datetime) -> Active:
        eq = random.choice(pf.ROUTE[step])
        dwell = timedelta(seconds=pf.STEP_SECONDS_LIVE[step])
        conn.execute("INSERT INTO product_process (product_id, equipment_id, step_no, status, in_ts) "
                     "VALUES (%s,%s,%s,'IN_PROGRESS',%s)", (pid, eq, step, now))
        insert_outbox(conn, build_event(self.ds, "step_in", pid, now, step_no=step, equipment_id=eq))
        if step == pf.INSPECTION_STEP:
            self.inspects += 1
            late = self.late and self.inspects % LATE_EVERY == 0
            end = now - timedelta(seconds=LATE_SHIFT_S) if late else now + dwell
            insert_outbox(conn, build_event(self.ds, "inspect_arrived", pid, now, equipment_id=eq,
                                            step_no=step, dwell_end_ts=end.isoformat()))
        return Active(pid, step, eq, now + dwell)

    def _ensure_lot(self, conn, now: datetime) -> str:
        if self.lot_id is None or self.lot_count >= LOT_SIZE:
            n = conn.execute("SELECT count(*) AS n FROM material_lot WHERE dataset_id=%s", (self.ds,)).fetchone()["n"]
            self.lot_id = f"LOT-{self.ds}-{now:%Y%m%d-%H%M%S}"
            conn.execute("INSERT INTO material_lot (lot_id, dataset_id, supplier_id) VALUES (%s,%s,%s) "
                         "ON CONFLICT DO NOTHING", (self.lot_id, self.ds, pf.SUPPLIERS[n % len(pf.SUPPLIERS)]))
            self.lot_count = 0
        return self.lot_id

    def create_product(self) -> Active:
        now = utcnow()
        pid = f"P-{now:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}"
        with db.tx() as conn:
            lot = self._ensure_lot(conn, now)
            conn.execute(
                "INSERT INTO product (product_id, dataset_id, route_version_id, lot_id, line, shift, created_at) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (pid, self.ds, pf.ROUTE_VERSION, lot, pf.LINE, pf.shift_of(now.hour), now))
            insert_outbox(conn, build_event(self.ds, "created", pid, now, lot_id=lot))
            act = self._enter_step(conn, pid, 1, now)
        self.lot_count += 1
        self.committed()
        return act

    def advance(self, a: Active, resumed: bool = False) -> Active | None:
        """현재 단계를 닫고 다음 단계에 투입한다. 마지막 단계면 None."""
        now = utcnow()
        with db.tx() as conn:
            conn.execute(
                "UPDATE product_process SET status='DONE', out_ts=GREATEST(%s, in_ts), "
                "resume_count = resume_count + %s WHERE product_id=%s AND step_no=%s AND status='IN_PROGRESS'",
                (now, 1 if resumed else 0, a.product_id, a.step_no))
            insert_outbox(conn, build_event(self.ds, "step_out", a.product_id, now, step_no=a.step_no,
                                            equipment_id=a.equipment_id))
            nxt = None if a.step_no >= max(pf.ROUTE) else self._enter_step(conn, a.product_id, a.step_no + 1, now)
        self.committed()
        return nxt

    def resume(self) -> list[Active]:
        """IN_PROGRESS 공정을 이어서 진행 (설계서 v1.5). 멈춘 시간만큼 지난 현재 시각을 out_ts로 쓴다."""
        with db.tx() as conn:
            rows = conn.execute(
                "SELECT pp.product_id, pp.step_no, pp.equipment_id FROM product_process pp "
                "JOIN product p USING (product_id) WHERE p.dataset_id=%s AND pp.status='IN_PROGRESS' "
                "ORDER BY pp.in_ts", (self.ds,)).fetchall()
        out = []
        for r in rows:
            nxt = self.advance(Active(r["product_id"], r["step_no"], r["equipment_id"], utcnow()), resumed=True)
            if nxt:
                out.append(nxt)
        if rows:
            log.info("재기동: IN_PROGRESS %d건 이어서 진행", len(rows))
        return out


# ------------------------------------------------------------ Outbox 발행
class Publisher(threading.Thread):
    def __init__(self, client, dataset: str):
        super().__init__(name="outbox-publisher", daemon=True)
        self.client, self.ds = client, dataset
        self.halt = threading.Event()

    def run(self) -> None:
        while not self.halt.is_set():
            try:
                n = self.publish_batch()
            except Exception:
                log.exception("발행 루프 오류")
                n = 0
            if n == 0:
                self.halt.wait(0.2)

    def publish_batch(self) -> int:
        with db.tx() as conn:
            rows = conn.execute(
                "SELECT event_id, topic, payload FROM outbox_event WHERE published_at IS NULL AND dataset_id=%s "
                "ORDER BY created_at LIMIT %s", (self.ds, BATCH)).fetchall()
        for r in rows:
            err = self._publish_one(r)
            with db.tx() as conn:
                if err is None:
                    conn.execute("UPDATE outbox_event SET published_at=now(), publish_attempts=publish_attempts+1 "
                                 "WHERE event_id=%s", (r["event_id"],))
                else:
                    conn.execute("UPDATE outbox_event SET publish_attempts=publish_attempts+1, last_error=%s "
                                 "WHERE event_id=%s", (err[:500], r["event_id"]))
            if err is not None:
                self.halt.wait(1.0)
                break
        return len(rows)

    def _publish_one(self, r: dict) -> str | None:
        if not self.client.is_connected():
            return "MQTT not connected"
        try:
            info = self.client.publish(r["topic"], json.dumps(r["payload"]), qos=1)
            info.wait_for_publish(timeout=PUBLISH_TIMEOUT_S)
            return None if info.is_published() else "PUBACK timeout"
        except Exception as e:
            return f"{type(e).__name__}: {e}"


def unpublished(ds: str) -> int:
    with db.tx() as conn:
        return conn.execute("SELECT count(*) AS n FROM outbox_event WHERE published_at IS NULL AND dataset_id=%s",
                            (ds,)).fetchone()["n"]


# ------------------------------------------------------------ main
def run(sim: Sim, g: ProcessGuard, count: int, interval: float) -> None:
    active = sim.resume()
    created = 0
    next_create = utcnow()
    while not g.stop.is_set():
        try:
            now = utcnow()
            if (count == 0 or created < count) and now >= next_create:
                active.append(sim.create_product())
                created += 1
                next_create = now + timedelta(seconds=interval)
            active = _advance_due(sim, active)
            if count and created >= count and not active and unpublished(sim.ds) == 0:
                log.info("count 완료")
                return
        except Exception:
            log.exception("tick 오류 (상태는 커밋된 것만 반영)")
            g.stop.wait(1.0)
        g.stop.wait(TICK_S)


def _advance_due(sim: Sim, active: list[Active]) -> list[Active]:
    now, keep = utcnow(), []
    for a in active:
        if a.ends_at > now:
            keep.append(a)
            continue
        nxt = sim.advance(a)
        if nxt:
            keep.append(nxt)
    return keep


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=0, help="만들 제품 수 (0=계속)")
    ap.add_argument("--interval", type=float, default=section("line")["product_interval_s"])
    ap.add_argument("--fault-kill-after-commit", action="store_true")
    ap.add_argument("--fault-late-inspect", action="store_true")
    args = ap.parse_args()
    setup_logging("sim_production")
    ds = section("line")["live_dataset_id"]
    with ProcessGuard("sim_production") as g:
        client = mqttc.make_client("sim_production")
        mqttc.connect(client, clean_start=False)
        client.loop_start()
        pub = Publisher(client, ds)
        pub.start()
        g.ready()
        try:
            run(Sim(ds, args.fault_kill_after_commit, args.fault_late_inspect), g, args.count, args.interval)
        finally:
            pub.halt.set()
            pub.join(timeout=PUBLISH_TIMEOUT_S + 2)
            client.loop_stop()
            client.disconnect()


if __name__ == "__main__":
    main()
