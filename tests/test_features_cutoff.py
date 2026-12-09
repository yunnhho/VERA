import uuid
from datetime import datetime, timedelta, timezone

import pytest
from psycopg.types.json import Jsonb

from pilot import db
from pilot.analysis import features, loader

pytestmark = pytest.mark.db
T0 = datetime(2026, 2, 1, tzinfo=timezone.utc)


def at(s: float) -> datetime:
    return T0 + timedelta(seconds=s)


@pytest.fixture()
def world():
    ds = f"T-{uuid.uuid4().hex[:8]}"
    pid = f"{ds}-P1"
    with db.tx() as c:
        ts_id, cam_id = loader.ensure_synthetic_refs(c)
        c.execute("INSERT INTO dataset (dataset_id, kind, seed, generator_version) VALUES (%s,'B',1,'t')", (ds,))
        c.execute("INSERT INTO material_lot (lot_id, dataset_id, supplier_id, grade) VALUES (%s,%s,'SUP-A','A')", (f"{ds}-L", ds))
        c.execute("INSERT INTO product (product_id, dataset_id, route_version_id, lot_id, line, shift, created_at) "
                  "VALUES (%s,%s,'R1',%s,'L1','A',%s)", (pid, ds, f"{ds}-L", at(0)))
        for step, eq, a, b in ((3, "EQ-OVN-02", 0, 900), (5, "EQ-INS-01", 1000, 1030)):
            c.execute("INSERT INTO product_process (product_id, equipment_id, step_no, status, in_ts, out_ts) "
                      "VALUES (%s,%s,%s,'DONE',%s,%s)", (pid, eq, step, at(a), at(b)))
        job = c.execute("INSERT INTO inspection_job (event_id, product_id, dataset_id, equipment_id, state, dwell_end_ts, "
                        "capture_started_at, frame_acquired_at, image_path, image_sha256) VALUES (%s,%s,%s,'EQ-INS-01','DONE',%s,%s,%s,'x',%s) "
                        "RETURNING job_id", (str(uuid.uuid4()), pid, ds, at(1030), at(1009), at(1010), "0" * 64)).fetchone()
        c.execute("INSERT INTO inspection (product_id, dataset_id, method, result, is_final, job_id, image_path, image_sha256, "
                  "model_id, threshold_set_id, camera_config_id, captured_at, inferred_at) VALUES "
                  "(%s,%s,'AI','OK',true,%s,'x',%s,'synthetic-vision-v0',%s,%s,%s,%s)",
                  (pid, ds, job["job_id"], "0" * 64, ts_id, cam_id, at(1010), at(1011)))
    return ds, pid


def reading(c, ds, eq, metric, event, recv, value):
    mid = str(uuid.uuid4())
    c.execute("INSERT INTO mqtt_message (msg_id, dataset_id, source, topic, payload, payload_hash, event_ts, received_ts) "
              "VALUES (%s,%s,'BULK','t',%s,%s,%s,%s)", (mid, ds, Jsonb({}), "0" * 64, at(event), at(recv)))
    c.execute("INSERT INTO sensor_reading (msg_id, metric, dataset_id, equipment_id, event_ts, received_ts, value) "
              "VALUES (%s,%s,%s,%s,%s,%s,%s)", (mid, metric, ds, eq, at(event), at(recv), value))


def snapshot(ds, pid):
    features.build_snapshots(ds)
    with db.tx() as c:
        r = c.execute("SELECT cutoff_ts, features FROM feature_snapshot WHERE product_id = %s", (pid,)).fetchone()
    return r["cutoff_ts"], r["features"]


def test_late_received_and_post_cutoff_values_excluded_and_interval_clipped(world):
    ds, pid = world
    with db.tx() as c:
        for i in range(60):
            reading(c, ds, "EQ-OVN-02", "humidity", 10 + 10 * i, 11 + 10 * i, 50.0)
        reading(c, ds, "EQ-OVN-02", "humidity", 899, 900, 70.0)       # 구간 안, 수신도 cutoff 이전 -> 포함
        reading(c, ds, "EQ-OVN-02", "humidity", 200, 5000, 999.0)     # 수신이 cutoff 이후 -> 제외
        reading(c, ds, "EQ-INS-01", "temperature", 1005, 1006, 24.0)  # INS 구간 [1000, cutoff 1010] 안
        reading(c, ds, "EQ-INS-01", "temperature", 1020, 1006, 99.0)  # 발생이 cutoff 이후(구간 밖) -> 제외
    cutoff, f = snapshot(ds, pid)
    assert cutoff == at(1010)
    assert f["ovn02_humidity_max"] == 70.0
    assert 50.0 < f["ovn02_humidity_mean"] < 51.0
    assert f["ins01_temperature_mean"] == 24.0 and f["ins01_temperature_max"] == 24.0
    assert f["ovn01_humidity_mean"] is None                         # 방문하지 않은 설비


def test_alert_detected_after_cutoff_excluded_and_clipped(world):
    ds, pid = world
    with db.tx() as c:
        for start, end, det in ((100, 200, 110), (300, 800, 2000), (400, 5000, 410)):
            c.execute("INSERT INTO alert (dataset_id, equipment_id, metric, rule, rule_version, start_ts, end_ts, detected_at) "
                      "VALUES (%s,'EQ-OVN-02','humidity','SPEC','t',%s,%s,%s)", (ds, at(start), at(end), at(det)))
    _, f = snapshot(ds, pid)
    assert f["ovn02_alert_n"] == 2.0            # detected_at 이 cutoff 이후인 Alert 제외
    assert f["ovn02_alert_s"] == 100.0 + 500.0  # 400..5000 은 방문 끝(900)/cutoff 에서 잘림


def test_maintenance_requires_both_timestamps_before_cutoff(world):
    ds, pid = world
    with db.tx() as c:
        for ts, rec in ((-3600, -3000), (10, 3000)):
            c.execute("INSERT INTO maintenance_log (dataset_id, equipment_id, ts, recorded_at, type) VALUES (%s,'EQ-PRS-01',%s,%s,'PM')",
                      (ds, at(ts), at(rec)))
    _, f = snapshot(ds, pid)
    assert f["prs01_maint_h"] == pytest.approx((1010 + 3600) / 3600)


def test_snapshot_is_immutable_and_idempotent(world):
    ds, pid = world
    snapshot(ds, pid)
    assert features.build_snapshots(ds) == 0
