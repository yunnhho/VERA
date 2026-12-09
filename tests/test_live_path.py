import json
import time
import uuid
from datetime import timedelta

import pytest

from pilot import db, mqttc
from pilot.ingest.p1 import P1Ingestor
from pilot.proc import utcnow

pytestmark = [pytest.mark.db, pytest.mark.mqtt]
EQ = "EQ-OVN-01"


@pytest.fixture
def env():
    ds = "T-" + uuid.uuid4().hex[:8]
    with db.tx() as c:
        c.execute("INSERT INTO dataset (dataset_id, kind) VALUES (%s, 'LIVE')", (ds,))
    p1 = P1Ingestor(client_id="t_p1_" + ds, topic_filter=f"factory/{ds}/+/+/+", clean_start=True)
    p1.start()
    assert p1.subscribed.wait(10)
    pub = mqttc.make_client("t_pub_" + ds)
    mqttc.connect(pub, clean_start=True)
    pub.loop_start()
    yield ds, p1, pub
    pub.loop_stop(); pub.disconnect(); p1.close()


def send(pub, ds, cat, payload, topic=None):
    raw = payload if isinstance(payload, (bytes, str)) else json.dumps(payload)
    pub.publish(topic or f"factory/{ds}/L1/{EQ}/{cat}", raw, qos=1).wait_for_publish(5)


def msg(ts=None, temp=23.0):
    return {"msg_id": str(uuid.uuid4()), "ts": (ts or utcnow()).isoformat(), "metrics": {"temperature": temp}}


def count(sql, ds):
    with db.tx() as c:
        return c.execute(sql, (ds,)).fetchone()["n"]


def wait_for(sql, ds, n, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        if count(sql, ds) >= n:
            return
        time.sleep(0.2)
    raise AssertionError(f"{sql} < {n}")


QUAR = "SELECT count(*) n FROM message_quarantine WHERE topic LIKE 'factory/' || %s || '/%%'"
MSGS = "SELECT count(*) n FROM mqtt_message WHERE dataset_id=%s"


def test_ingest_dup_conflict_skew_and_alert(env):
    ds, p1, pub = env
    for _ in range(5):
        send(pub, ds, "env", msg())
    wait_for(MSGS, ds, 5)
    assert count("SELECT count(*) n FROM sensor_reading WHERE dataset_id=%s", ds) == 5

    dup = msg()
    send(pub, ds, "env", dup); send(pub, ds, "env", dup)               # 같은 hash
    changed = {**dup, "metrics": {"temperature": 24.0}}
    send(pub, ds, "env", changed)                                       # 같은 msg_id 다른 hash
    send(pub, ds, "env", msg(ts=utcnow() - timedelta(minutes=30)))      # CLOCK_SKEW
    send(pub, ds, "env", b"{broken")                                    # SCHEMA_INVALID
    send(pub, ds, "env", msg(temp=40.0))                                # SPEC 위반 + (범위는 정상) -> Alert
    wait_for(QUAR, ds, 2)
    wait_for("SELECT count(*) n FROM alert WHERE dataset_id=%s", ds, 1)
    assert count(MSGS, ds) == 5 + 1 + 1                                 # dup 1건 + alert용 1건
    assert count("SELECT count(*) n FROM mqtt_message_conflict c JOIN mqtt_message m USING (msg_id) "
                 "WHERE m.dataset_id=%s", ds) == 1
