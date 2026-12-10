"""Alert 태깅(설계서 4.2)과 시점 고정 독립 검증(12장 Alert 태깅 100% 일치)."""
import pytest

from pilot import db
from pilot.analysis import tagging
from tests.test_features_cutoff import at, world  # noqa: F401 (fixture)

pytestmark = pytest.mark.db


def alert(c, ds, eq, start, end):
    return c.execute("INSERT INTO alert (dataset_id, equipment_id, metric, rule, rule_version, start_ts, end_ts, "
                     "detected_at) VALUES (%s,%s,'humidity','SPEC','t',%s,%s,%s) RETURNING alert_id",
                     (ds, eq, at(start), at(end) if end is not None else None, at(start))).fetchone()["alert_id"]


def test_overlap_tagging_matches_independent_sql_and_open_or_future_rows_do_not_break(world):  # noqa: F811
    ds, pid = world                                       # EQ-OVN-02 방문 0~900, EQ-INS-01 1000~1030
    with db.tx() as c:
        hit = alert(c, ds, "EQ-OVN-02", 800, 1200)        # 방문과 겹침
        alert(c, ds, "EQ-OVN-02", 900, 950)               # 경계에서 맞닿기만 함 (열린 구간): 태깅 안 됨
        alert(c, ds, "EQ-INS-01", 1020, None)             # 진행 중: 비교 대상에서 빠짐
        c.execute("INSERT INTO product_process (product_id, equipment_id, step_no, status, in_ts) "
                  "VALUES (%s,'EQ-CTG-01',4,'IN_PROGRESS',%s)", (pid, at(5000)))   # asof 이후 시작한 공정
        alert(c, ds, "EQ-CTG-01", 4000, 4100)
    asof = at(2000)
    tagging.tag_alerts(ds, asof)
    with db.tx() as c:
        tagged = {r["alert_id"] for r in c.execute(
            "SELECT pa.alert_id FROM product_alert pa JOIN alert a USING (alert_id) WHERE a.dataset_id = %s", (ds,))}
    v = tagging.verify_tagging(ds, asof)
    assert hit in tagged
    assert v["match"] and v["expected"] == 1 and v["missing"] == 0 and v["extra"] == 0
