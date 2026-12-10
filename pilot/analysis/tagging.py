"""product_alert 태깅 (설계서 4.2 v1.3): 같은 설비에서 in_ts < alert.end_ts AND out_ts > alert.start_ts.

NULL 끝(진행 중 공정/Alert)은 계산 시각(asof)으로 본다. Alert 단위로 지우고 다시 넣는 일을 한 트랜잭션에서 한다.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

import psycopg

from pilot import db
from pilot.proc import utcnow

log = logging.getLogger(__name__)

SELECT_SQL = """
SELECT DISTINCT p.product_id, a.alert_id, a.rule_version
FROM alert a
JOIN product_process pp ON pp.equipment_id = a.equipment_id
JOIN product p ON p.product_id = pp.product_id AND p.dataset_id = a.dataset_id
WHERE a.dataset_id = %(ds)s AND a.alert_id = ANY(%(ids)s)
  AND pp.in_ts > a.start_ts - interval '1 day'      -- 인덱스용 사전 필터 (공정 체류는 하루 미만)
  AND pp.in_ts < COALESCE(a.end_ts, %(asof)s) AND COALESCE(pp.out_ts, %(asof)s) > a.start_ts"""

# 인수 검증용: 구간 겹침을 tstzrange 연산자(&&)로 따로 계산한다 (위 쿼리와 코드 경로를 공유하지 않는다)
EXPECTED_SQL = """
SELECT DISTINCT pp.product_id, a.alert_id
FROM alert a, product_process pp, product p
WHERE a.dataset_id = %(ds)s AND p.dataset_id = a.dataset_id AND pp.product_id = p.product_id
  AND pp.equipment_id = a.equipment_id
  AND pp.in_ts > a.start_ts - interval '1 day'      -- 인덱스용 사전 필터 (공정 체류는 하루 미만)
  AND a.end_ts <= %(asof)s AND pp.in_ts < %(asof)s   -- 시점 고정: asof 전에 끝난 Alert만 (LIVE는 계속 진행 중)
  AND tstzrange(pp.in_ts, COALESCE(pp.out_ts, %(asof)s), '()') && tstzrange(a.start_ts, a.end_ts, '()')"""


def tag_alerts(dataset_id: str, asof: datetime | None = None, recent: timedelta | None = None,
               run=None, conn: psycopg.Connection | None = None) -> int:
    """대상 Alert(전체, 또는 진행 중이거나 recent 안에 닫힌 것)를 삭제 후 재삽입. 반환: 삽입 행 수."""
    asof = asof or utcnow()

    def work(c: psycopg.Connection) -> int:
        where, args = "dataset_id = %s", [dataset_id]
        if recent is not None:
            where += " AND (end_ts IS NULL OR end_ts >= %s)"
            args.append(asof - recent)
        ids = [r["alert_id"] for r in c.execute(f"SELECT alert_id FROM alert WHERE {where}", args)]
        if not ids:
            return 0
        c.execute("DELETE FROM product_alert WHERE alert_id = ANY(%s)", (ids,))
        rows = c.execute(SELECT_SQL, {"ds": dataset_id, "ids": ids, "asof": asof}).fetchall()
        rid = run.run_id if run else None
        with c.cursor() as cur:
            cur.executemany("INSERT INTO product_alert (product_id, alert_id, rule_version, job_run_id) "
                            "VALUES (%s, %s, %s, %s)",
                            [(r["product_id"], r["alert_id"], r["rule_version"], rid) for r in rows])
        return len(rows)

    if conn is not None:
        return work(conn)
    with (run.fenced_tx() if run else db.tx()) as c:
        return work(c)


def verify_tagging(dataset_id: str, asof: datetime, conn: psycopg.Connection | None = None) -> dict:
    """asof 시각으로 고정해 독립 SQL로 다시 계산하고 저장된 product_alert와 비교한다.

    asof 전에 끝난 Alert만 비교한다: 끝난 Alert의 태깅은 이후 재태깅에도 바뀌지 않는다. 진행 중 Alert는 제외.
    """
    def work(c):
        exp = {(r["product_id"], r["alert_id"]) for r in c.execute(EXPECTED_SQL, {"ds": dataset_id, "asof": asof})}
        got = {(r["product_id"], r["alert_id"]) for r in c.execute(
            "SELECT pa.product_id, pa.alert_id FROM product_alert pa JOIN alert a USING (alert_id) "
            "WHERE a.dataset_id = %s AND a.end_ts <= %s", (dataset_id, asof))}
        return {"expected": len(exp), "stored": len(got), "missing": len(exp - got), "extra": len(got - exp),
                "match": exp == got}
    if conn is not None:
        return work(conn)
    with db.tx() as c:
        return work(c)


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)
    ds = sys.argv[1]
    now = utcnow()
    log.info("tagged %d", tag_alerts(ds, now))
    log.info("verify %s", verify_tagging(ds, now))
