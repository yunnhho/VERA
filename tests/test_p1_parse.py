import json
import uuid
from datetime import datetime, timedelta, timezone

from pilot.ingest.p1 import Catalog, parse_message, payload_hash

NOW = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
CAT = Catalog({"temperature": (-10, 60), "oven_temp": (0, 400)}, frozenset({"LIVE"}), frozenset({"EQ-OVN-01"}))


def env(metrics=None, ts=NOW, msg_id=None):
    return json.dumps({"msg_id": msg_id or str(uuid.uuid4()), "ts": ts.isoformat(),
                       "metrics": metrics if metrics is not None else {"temperature": 23.1}}).encode()


def parse(raw, topic="factory/LIVE/L1/EQ-OVN-01/env", received=NOW):
    return parse_message(topic, raw, received, CAT)


def test_hash_ignores_key_order():
    assert payload_hash({"a": 1, "b": 2}) == payload_hash({"b": 2, "a": 1})
    assert payload_hash({"a": 1}) != payload_hash({"a": 2})


def test_env_ok_and_out_of_range():
    p = parse(env({"temperature": 99.0}))
    assert p.reason is None and p.readings[0].quality == "OUT_OF_RANGE"
    assert parse(env()).readings[0].quality == "OK"


def test_process_expands_set_actual():
    raw = env({"oven_temp": {"set": 180.0, "actual": 181.2}})
    p = parse(raw, "factory/LIVE/L1/EQ-OVN-01/process")
    assert p.reason is None and (p.readings[0].set_value, p.readings[0].actual_value) == (180.0, 181.2)


def test_quarantine_reasons():
    assert parse(b"{not json").reason == "SCHEMA_INVALID"
    assert parse(b"[1]").reason == "SCHEMA_INVALID"
    assert parse(env({"nope": 1})).reason == "UNKNOWN_METRIC"
    assert parse(env(), "factory/OTHER/L1/EQ-OVN-01/env").reason == "DATASET_MISMATCH"
    assert parse(env(), "factory/LIVE/L1/EQ-XXX/env").reason == "SCHEMA_INVALID"
    assert parse(env({"temperature": "hot"})).reason == "SCHEMA_INVALID"
    assert parse(env(ts=NOW - timedelta(minutes=11))).reason == "CLOCK_SKEW"
    assert parse(env(ts=NOW - timedelta(minutes=9))).reason is None


def test_raw_kept_when_unparsable():
    p = parse(b"\xff\xfe")
    assert p.payload is None and p.raw == b"\xff\xfe"


def test_product_event_uses_event_id_and_skips_skew():
    eid = str(uuid.uuid4())
    body = {"event_id": eid, "product_id": "P-1", "dataset_id": "LIVE", "event_type": "created",
            "ts": (NOW - timedelta(hours=2)).isoformat()}
    p = parse(json.dumps(body).encode(), "factory/LIVE/L1/product/created")
    assert p.reason is None and p.msg_id == eid and p.category == "product"
    body["dataset_id"] = "X"
    assert parse(json.dumps(body).encode(), "factory/LIVE/L1/product/created").reason == "DATASET_MISMATCH"
