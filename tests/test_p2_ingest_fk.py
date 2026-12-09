import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from pilot import db
from pilot.vision.worker import ingest_message


@pytest.mark.db
def test_event_for_unknown_product_is_quarantined_not_redelivered():
    now = datetime.now(timezone.utc)
    payload = {"event_id": str(uuid.uuid4()), "product_id": f"P-NONE-{uuid.uuid4().hex[:8]}",
               "dataset_id": "LIVE", "event_type": "inspect_arrived", "ts": now.isoformat(),
               "equipment_id": "EQ-INS-01", "dwell_end_ts": (now + timedelta(seconds=3)).isoformat()}
    topic = "factory/LIVE/L1/product/inspect_arrived"

    assert ingest_message(topic, json.dumps(payload).encode()) == "SCHEMA_INVALID"
    with db.tx() as conn:
        n = conn.execute("SELECT count(*) AS n FROM message_quarantine WHERE payload->>'event_id' = %s",
                         (payload["event_id"],)).fetchone()["n"]
    assert n == 1
