"""P1 Ingestor (설계서 4.2): MQTT 수신 -> 원본+측정값 한 트랜잭션 커밋 -> 수동 ACK. 룰/SPC Alert 판정.

위쪽은 순수 함수(파싱·검증·hash), 아래쪽이 DB/MQTT I/O다.
"""
from __future__ import annotations

import copy
import hashlib
import json
import logging
import math
import queue
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from psycopg.types.json import Jsonb

from pilot import db, mqttc, rules
from pilot.proc import ProcessGuard, setup_logging, utcnow

CLOCK_SKEW_S = 600
PRODUCT_EVENTS = ("created", "step_in", "step_out", "inspect_arrived")
CATEGORIES = ("env", "process", "equipment")
CACHE_S = 30
CONTROL_RELOAD_S = 60
BACKOFF_MAX_S = 15.0


# ---------------------------------------------------------------- 순수 로직
@dataclass(frozen=True)
class Catalog:
    ranges: dict          # metric -> (min, max)
    datasets: frozenset
    equipment: frozenset


@dataclass(frozen=True)
class Reading:
    metric: str
    value: float | None = None          # env 값
    set_value: float | None = None      # process
    actual_value: float | None = None   # process
    quality: str = "OK"

    @property
    def feed_value(self) -> float | None:
        return self.actual_value if self.actual_value is not None else self.value


@dataclass(frozen=True)
class Parsed:
    topic: str
    raw: bytes
    payload: object = None              # JSON 파싱 결과 (실패 시 None)
    reason: str | None = None           # 격리 사유 (None이면 저장 대상)
    dataset_id: str | None = None
    category: str | None = None         # env | process | equipment | product
    equipment_id: str | None = None
    msg_id: str | None = None
    event_ts: datetime | None = None
    payload_hash: str | None = None
    readings: tuple = ()


class UnknownMetric(Exception):
    pass


def payload_hash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _num(x) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise ValueError(f"not a finite number: {x!r}")
    return float(x)


def _ts(s) -> datetime:
    t = datetime.fromisoformat(s)
    if t.tzinfo is None:
        raise ValueError("naive timestamp")
    return t.astimezone(timezone.utc)


def _quality(metric: str, v: float | None, cat: Catalog) -> str:
    lo, hi = cat.ranges[metric]
    if v is None:
        return "OK"
    return "OUT_OF_RANGE" if (lo is not None and v < lo) or (hi is not None and v > hi) else "OK"


def _readings(category: str, metrics: dict, cat: Catalog) -> tuple:
    out = []
    for metric, val in metrics.items():
        if metric not in cat.ranges:
            raise UnknownMetric(metric)
        if category == "env":
            v = _num(val)
            out.append(Reading(metric, value=v, quality=_quality(metric, v, cat)))
        else:
            if not isinstance(val, dict) or "actual" not in val:
                raise ValueError("process metric needs {set, actual}")
            a = _num(val["actual"])
            s = _num(val["set"]) if val.get("set") is not None else None
            out.append(Reading(metric, set_value=s, actual_value=a, quality=_quality(metric, a, cat)))
    return tuple(out)


def parse_message(topic: str, raw: bytes, received: datetime, cat: Catalog) -> Parsed:
    """한 메시지를 저장 대상 또는 격리 대상으로 분류한다. DB 접근 없음."""
    try:
        payload = json.loads(raw)
    except ValueError:
        return Parsed(topic, raw, reason="SCHEMA_INVALID")

    def bad(reason: str, **kw) -> Parsed:
        return Parsed(topic, raw, payload=payload, reason=reason, **kw)

    segs = topic.split("/")
    if len(segs) != 5 or segs[0] != "factory" or not isinstance(payload, dict):
        return bad("SCHEMA_INVALID")
    ds = segs[1]
    if ds not in cat.datasets:
        return bad("DATASET_MISMATCH")
    h = payload_hash(payload)
    try:
        if segs[3] == "product":
            return _parse_product(topic, raw, payload, segs, h, bad)
        return _parse_sensor(topic, raw, payload, segs, h, received, cat, bad)
    except UnknownMetric:
        return bad("UNKNOWN_METRIC")
    except (KeyError, ValueError, TypeError, AttributeError):
        return bad("SCHEMA_INVALID")


def _parse_product(topic, raw, payload, segs, h, bad) -> Parsed:
    if segs[4] not in PRODUCT_EVENTS:
        return bad("SCHEMA_INVALID")
    if payload.get("dataset_id", segs[1]) != segs[1]:
        return bad("DATASET_MISMATCH")
    eid = str(uuid.UUID(str(payload["event_id"])))
    ts = _ts(payload["ts"])
    # 제품 이벤트는 재발행으로 늦게 올 수 있어 CLOCK_SKEW 대상이 아니다.
    return Parsed(topic, raw, payload, None, segs[1], "product", None, eid, ts, h)


def _parse_sensor(topic, raw, payload, segs, h, received, cat, bad) -> Parsed:
    ds, eq, category = segs[1], segs[3], segs[4]
    if category not in CATEGORIES or eq not in cat.equipment:
        return bad("SCHEMA_INVALID")
    msg_id = str(uuid.UUID(str(payload["msg_id"])))
    ts = _ts(payload["ts"])
    metrics = payload["metrics"]
    if not isinstance(metrics, dict):
        return bad("SCHEMA_INVALID")
    readings = () if category == "equipment" else _readings(category, metrics, cat)
    if abs((received - ts).total_seconds()) > CLOCK_SKEW_S:
        return bad("CLOCK_SKEW")
    return Parsed(topic, raw, payload, None, ds, category, eq, msg_id, ts, h, readings)


# ---------------------------------------------------------------- DB 저장
def load_catalog(conn) -> Catalog:
    ranges = {r["metric"]: (r["min_value"], r["max_value"])
              for r in conn.execute("SELECT metric, min_value, max_value FROM metric_catalog")}
    ds = frozenset(r["dataset_id"] for r in conn.execute("SELECT dataset_id FROM dataset"))
    eq = frozenset(r["equipment_id"] for r in conn.execute("SELECT equipment_id FROM equipment"))
    return Catalog(ranges, ds, eq)


def store(conn, p: Parsed, received: datetime) -> str:
    """STORED | DUP | CONFLICT | QUARANTINED. 호출자가 트랜잭션을 연다."""
    if p.reason:
        conn.execute(
            "INSERT INTO message_quarantine (topic, payload, raw_payload, reason, received_ts) "
            "VALUES (%s, %s, %s, %s, %s)",
            (p.topic, Jsonb(p.payload) if p.payload is not None else None,
             p.raw if p.payload is None else None, p.reason, received))
        return "QUARANTINED"
    row = conn.execute(
        "INSERT INTO mqtt_message (msg_id, dataset_id, source, topic, payload, payload_hash, event_ts, received_ts) "
        "VALUES (%s, %s, 'MQTT', %s, %s, %s, %s, %s) ON CONFLICT (msg_id) DO NOTHING RETURNING msg_id",
        (p.msg_id, p.dataset_id, p.topic, Jsonb(p.payload), p.payload_hash, p.event_ts, received)).fetchone()
    if row is None:
        return _dup_or_conflict(conn, p, received)
    _insert_readings(conn, p, received)
    return "STORED"


def _dup_or_conflict(conn, p: Parsed, received: datetime) -> str:
    old = conn.execute("SELECT payload_hash FROM mqtt_message WHERE msg_id = %s", (p.msg_id,)).fetchone()
    if old["payload_hash"] == p.payload_hash:
        return "DUP"
    seen = conn.execute("SELECT 1 FROM mqtt_message_conflict WHERE msg_id = %s AND payload_hash = %s",
                        (p.msg_id, p.payload_hash)).fetchone()
    if seen is None:
        conn.execute(
            "INSERT INTO mqtt_message_conflict (msg_id, topic, payload, payload_hash, received_ts) "
            "VALUES (%s, %s, %s, %s, %s)", (p.msg_id, p.topic, Jsonb(p.payload), p.payload_hash, received))
    return "CONFLICT"


def _insert_readings(conn, p: Parsed, received: datetime) -> None:
    cur = conn.cursor()
    if p.category == "env":
        cur.executemany(
            "INSERT INTO sensor_reading (msg_id, metric, dataset_id, equipment_id, event_ts, received_ts, value, quality_flag) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            [(p.msg_id, r.metric, p.dataset_id, p.equipment_id, p.event_ts, received, r.value, r.quality)
             for r in p.readings])
    elif p.category == "process":
        cur.executemany(
            "INSERT INTO process_param (msg_id, param, dataset_id, equipment_id, event_ts, received_ts, set_value, actual_value, quality_flag) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            [(p.msg_id, r.metric, p.dataset_id, p.equipment_id, p.event_ts, received, r.set_value, r.actual_value,
              r.quality) for r in p.readings])


# ---------------------------------------------------------------- Alert
class AlertEngine:
    """(dataset, equipment, metric)별 AlertTracker. 트랜잭션이 커밋돼야 상태를 반영한다."""

    def __init__(self):
        self.trackers: dict[tuple, rules.AlertTracker] = {}
        self.control = rules.control_limits()
        self._loaded = time.monotonic()

    def reload_if_due(self) -> None:
        if time.monotonic() - self._loaded < CONTROL_RELOAD_S:
            return
        self.control = rules.control_limits()
        self._loaded = time.monotonic()
        for (_, eq, metric), tr in self.trackers.items():
            tr.limits = rules.limits_for(eq, metric, self.control)

    def _tracker(self, conn, key: tuple) -> rules.AlertTracker:
        if key in self.trackers:
            return self.trackers[key]
        ds, eq, metric = key
        tr = rules.AlertTracker(rules.limits_for(eq, metric, self.control))
        for a in conn.execute("SELECT rule, start_ts FROM alert WHERE dataset_id=%s AND equipment_id=%s "
                              "AND metric=%s AND end_ts IS NULL", key):   # 열린 Alert 채택
            tr._states[a["rule"]] = rules._RuleState(open_since=a["start_ts"])
        return tr

    def evaluate(self, conn, p: Parsed, received: datetime) -> dict:
        """DB에 open/close를 쓰고, 커밋 뒤 commit()에 넘길 tracker 사본을 돌려준다."""
        staged: dict = {}
        for r in p.readings:
            if r.feed_value is None:
                continue
            key = (p.dataset_id, p.equipment_id, r.metric)
            tr = staged.get(key) or copy.deepcopy(self._tracker(conn, key))
            for ev in tr.feed(p.event_ts, r.feed_value, received):
                self._write(conn, key, ev)
            staged[key] = tr
        return staged

    @staticmethod
    def _write(conn, key: tuple, ev: rules.Event) -> None:
        if ev.kind == "open":
            conn.execute(
                "INSERT INTO alert (dataset_id, equipment_id, metric, rule, rule_version, start_ts, detected_at) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (*key, ev.rule, rules.RULE_VERSION, ev.ts, max(ev.detected_at, ev.ts)))
        else:
            conn.execute("UPDATE alert SET end_ts = GREATEST(%s, start_ts) WHERE dataset_id=%s AND equipment_id=%s "
                         "AND metric=%s AND rule=%s AND end_ts IS NULL", (ev.ts, *key, ev.rule))

    def commit(self, staged: dict) -> None:
        self.trackers.update(staged)


# ---------------------------------------------------------------- MQTT 수신기
class P1Ingestor:
    def __init__(self, client_id: str = "p1_ingestor", topic_filter: str = "factory/+/+/+/+",
                 clean_start: bool = False):
        self.log = logging.getLogger("p1")
        self.topic_filter, self.clean_start = topic_filter, clean_start
        self.client = mqttc.make_client(client_id, manual_ack=True)
        self.q: queue.Queue = queue.Queue()
        self.stop = threading.Event()
        self.subscribed = threading.Event()
        self.alerts = AlertEngine()
        self._catalog: Catalog | None = None
        self._catalog_at = 0.0
        self.counts: dict[str, int] = {}
        self._worker = threading.Thread(target=self._work, name="p1-worker", daemon=True)

    def start(self) -> None:
        self.client.on_connect = self._on_connect
        self.client.on_subscribe = lambda *a: self.subscribed.set()
        self.client.on_message = lambda c, u, m: self.q.put(m)
        self._worker.start()
        mqttc.connect(self.client, clean_start=self.clean_start)
        self.client.loop_start()

    def close(self) -> None:
        self.stop.set()
        self.client.loop_stop()
        self.client.disconnect()
        self._worker.join(timeout=5)

    def _on_connect(self, client, _u, _f, rc, _p) -> None:
        if rc.is_failure:
            self.log.error("MQTT 접속 실패: %s", rc)
            return
        self.subscribed.clear()
        client.subscribe(self.topic_filter, qos=1)

    # -- worker: 도착 순서대로 한 건씩. 커밋 뒤에만 ACK
    def _work(self) -> None:
        while not self.stop.is_set():
            try:
                msg = self.q.get(timeout=0.5)
            except queue.Empty:
                continue
            if self._process_with_retry(msg) and msg.qos > 0:
                self.client.ack(msg.mid, msg.qos)

    def _process_with_retry(self, msg) -> bool:
        delay = 0.5
        while not self.stop.is_set():
            try:
                self.handle(msg.topic, bytes(msg.payload), utcnow())
                return True
            except Exception:
                self.log.exception("DB 처리 실패, %.1fs 뒤 재시도 (ACK 보류)", delay)
                self.stop.wait(delay)
                delay = min(delay * 2, BACKOFF_MAX_S)
        return False   # 종료 중: ACK하지 않으면 재전달된다

    def _get_catalog(self, conn, force: bool = False) -> Catalog:
        if force or self._catalog is None or time.monotonic() - self._catalog_at > CACHE_S:
            self._catalog, self._catalog_at = load_catalog(conn), time.monotonic()
        return self._catalog

    def handle(self, topic: str, raw: bytes, received: datetime) -> str:
        """메시지 한 건을 한 트랜잭션으로 처리한다. 예외면 롤백되고 호출자가 재시도한다."""
        self.alerts.reload_if_due()
        with db.tx() as conn:
            p = parse_message(topic, raw, received, self._get_catalog(conn))
            if p.reason == "DATASET_MISMATCH" or (p.reason == "SCHEMA_INVALID" and p.payload is not None):
                # 마스터 데이터가 늦게 추가됐을 수 있으니 캐시를 새로 읽고 한 번 더 판정
                p = parse_message(topic, raw, received, self._get_catalog(conn, force=True))
            status = store(conn, p, received)
            staged = self.alerts.evaluate(conn, p, received) if status == "STORED" else {}
        self.alerts.commit(staged)
        self.counts[status] = self.counts.get(status, 0) + 1
        return status


def main() -> None:
    log = setup_logging("p1_ingestor")
    with ProcessGuard("p1_ingestor") as g:
        p1 = P1Ingestor()
        p1.start()
        if not p1.subscribed.wait(30):
            raise SystemExit("SUBACK 대기 시간 초과")
        g.ready()
        last = time.monotonic()
        while not g.stop.wait(1.0):
            if time.monotonic() - last > 30:
                log.info("처리 건수 %s", p1.counts)
                last = time.monotonic()
        p1.close()


if __name__ == "__main__":
    main()
