"""Feature 사전(fv1)과 Snapshot 생성 (설계서 4.3 v1.3/v1.4/v1.5).

cutoff = 제품의 최초 AI 검사 captured_at. 원천별 규칙:
  sensor_reading/process_param : event_ts, received_ts 모두 cutoff 이전, 공정 구간 [in_ts, min(out_ts, cutoff)] 안
  maintenance_log              : ts, recorded_at 모두 cutoff 이전
  alert                        : start_ts <= cutoff AND detected_at <= cutoff, 구간을 cutoff에서 자름
  product_process              : in_ts < cutoff 인 방문만
표본 부족(기대 표본의 50% 미만)이면 값은 NULL, 충족률(*_fill)은 별도 Feature.
"""
from __future__ import annotations

import json
import logging
import math
from collections import defaultdict
from dataclasses import dataclass

import pandas as pd
from psycopg.types.json import Jsonb

from pilot import db
from pilot.config import ROOT
from pilot.sim import profile as P

log = logging.getLogger(__name__)
FEATURE_VERSION = "fv1"
MIN_FILL = 0.5
DOC_PATH = ROOT / "docs" / "feature_dictionary_fv1.md"
UNITS = {"temperature": "degC", "humidity": "%RH", "dust": "ug/m3", "vibration": "mm/s", "mix_speed": "rpm",
         "press_pressure": "MPa", "oven_temp": "degC", "coating_speed": "m/min"}
PERIOD = {"temperature": 10, "humidity": 10, "dust": 30, "vibration": 5}
for _e, (_p, _s, _sd) in P.PROCESS_PARAM.items():
    PERIOD[_p] = 5
EQS = list(P.EQUIPMENT)
CAT_FEATURES = ("supplier_id", "grade", "shift", "step3_equipment")


def eq_key(equipment_id: str) -> str:
    return equipment_id.replace("EQ-", "").replace("-", "").lower()


@dataclass(frozen=True)
class FeatureDef:
    name: str
    dtype: str            # num | cat
    source: str
    join_key: str
    window: str
    agg: str
    unit: str
    missing: str
    description: str


def dictionary() -> list[FeatureDef]:
    out = [
        FeatureDef("supplier_id", "cat", "material_lot.supplier_id", "product.lot_id", "-", "-", "-", "없으면 NA", "공급업체"),
        FeatureDef("grade", "cat", "material_lot.grade", "product.lot_id", "-", "-", "-", "없으면 NA", "자재 등급"),
        FeatureDef("shift", "cat", "product.shift", "product_id", "-", "-", "-", "없으면 NA", "교대조"),
        FeatureDef("step3_equipment", "cat", "product_process.equipment_id (step 3)", "product_id", "in_ts < cutoff",
                   "-", "-", "방문 전이면 NA", "경화 공정에 쓴 설비"),
    ]
    win = "[in_ts, min(out_ts, cutoff)], event_ts/received_ts <= cutoff"
    for e in EQS:
        k = eq_key(e)
        for m in P.ENV_METRICS:
            for agg in ("mean", "max"):
                out.append(FeatureDef(f"{k}_{m}_{agg}", "num", "sensor_reading.value", "dataset_id+equipment_id",
                                      win, agg, UNITS[m], "표본<50% 또는 미방문이면 NULL", f"{e} {m} {agg}"))
            out.append(FeatureDef(f"{k}_{m}_fill", "num", "sensor_reading", "dataset_id+equipment_id", win,
                                  "min(1, n / (구간초/측정주기))", "ratio", "미방문이면 NULL", f"{e} {m} 표본 충족률"))
    for e, (par, _s, _sd) in P.PROCESS_PARAM.items():
        k = eq_key(e)
        for suf, agg, d in (("mean", "avg(actual)", "평균 실측"), ("std", "stddev_samp(actual)", "표준편차"),
                            ("dev", "avg(abs(actual - set))", "설정 대비 평균 절대 편차")):
            out.append(FeatureDef(f"{k}_{par}_{suf}", "num", "process_param.actual_value/set_value",
                                  "dataset_id+equipment_id", win, agg, UNITS[par], "표본<50% 또는 미방문이면 NULL",
                                  f"{e} {par} {d}"))
        out.append(FeatureDef(f"{k}_{par}_fill", "num", "process_param", "dataset_id+equipment_id", win,
                              "min(1, n / (구간초/측정주기))", "ratio", "미방문이면 NULL", f"{e} {par} 표본 충족률"))
    for e in EQS:
        k = eq_key(e)
        out.append(FeatureDef(f"{k}_maint_h", "num", "maintenance_log.ts", "dataset_id+equipment_id",
                              "ts<=cutoff AND recorded_at<=cutoff", "cutoff - max(ts)", "hour", "정비 없으면 NULL",
                              f"{e} 마지막 정비 후 경과 시간"))
        out.append(FeatureDef(f"{k}_alert_n", "num", "alert", "dataset_id+equipment_id",
                              "start_ts<=cutoff AND detected_at<=cutoff, 방문 구간과 겹침", "count", "count",
                              "미방문이면 NULL", f"{e} 방문 중 Alert 건수"))
        out.append(FeatureDef(f"{k}_alert_s", "num", "alert", "dataset_id+equipment_id",
                              "[start_ts, min(end_ts, cutoff)] 와 방문 구간의 겹침", "sum(duration)", "s",
                              "미방문이면 NULL", f"{e} 방문 중 Alert 지속 시간"))
    return out


def feature_names() -> list[str]:
    return [f.name for f in dictionary()]


def write_docs() -> None:
    d = dictionary()
    lines = [f"# Feature 사전 {FEATURE_VERSION}", "",
             "cutoff = 제품의 최초 AI 검사 captured_at. 코드: `pilot/analysis/features.py` (이 문서는 코드에서 생성).",
             "", "| name | dtype | source | join key | window | agg | unit | missing | description |",
             "|---|---|---|---|---|---|---|---|---|"]
    lines += [f"| {f.name} | {f.dtype} | {f.source} | {f.join_key} | {f.window} | {f.agg} | {f.unit} | {f.missing} "
              f"| {f.description} |" for f in d]
    lines += ["", "```json", json.dumps([f.__dict__ for f in d], ensure_ascii=False, indent=1), "```", ""]
    DOC_PATH.write_text("\n".join(lines), encoding="utf-8")


# ----------------------------------------------------------------------------- SQL
CUT_SQL = """
CREATE TEMP TABLE _cut ON COMMIT DROP AS
SELECT p.product_id, fa.cutoff, l.supplier_id, l.grade, p.shift
FROM product p
JOIN material_lot l ON l.lot_id = p.lot_id AND l.dataset_id = p.dataset_id
JOIN (SELECT product_id, min(captured_at) AS cutoff FROM inspection
      WHERE dataset_id = %(ds)s AND method = 'AI' AND captured_at IS NOT NULL GROUP BY product_id) fa
  ON fa.product_id = p.product_id
WHERE p.dataset_id = %(ds)s AND NOT p.route_violation
  AND NOT EXISTS (SELECT 1 FROM feature_snapshot s WHERE s.product_id = p.product_id
                  AND s.feature_version = %(fv)s)
  AND (%(only)s::text[] IS NULL OR p.product_id = ANY(%(only)s))"""
VIS_SQL = """
CREATE TEMP TABLE _vis ON COMMIT DROP AS
SELECT c.product_id, pp.step_no, pp.equipment_id, pp.in_ts,
       LEAST(COALESCE(pp.out_ts, c.cutoff), c.cutoff) AS end_ts, c.cutoff
FROM _cut c JOIN product_process pp ON pp.product_id = c.product_id
WHERE pp.in_ts < c.cutoff"""
ENV_SQL = """
SELECT v.product_id, v.equipment_id, sr.metric, count(*) AS n, avg(sr.value) AS mean, max(sr.value) AS mx
FROM _vis v JOIN sensor_reading sr
  ON sr.dataset_id = %(ds)s AND sr.equipment_id = v.equipment_id
 AND sr.event_ts >= v.in_ts AND sr.event_ts <= v.end_ts AND sr.received_ts <= v.cutoff
WHERE sr.value IS NOT NULL GROUP BY 1, 2, 3"""
PROC_SQL = """
SELECT v.product_id, v.equipment_id, pr.param, count(*) AS n, avg(pr.actual_value) AS mean,
       stddev_samp(pr.actual_value) AS sd, avg(abs(pr.actual_value - pr.set_value)) AS dev
FROM _vis v JOIN process_param pr
  ON pr.dataset_id = %(ds)s AND pr.equipment_id = v.equipment_id
 AND pr.event_ts >= v.in_ts AND pr.event_ts <= v.end_ts AND pr.received_ts <= v.cutoff
WHERE pr.actual_value IS NOT NULL GROUP BY 1, 2, 3"""
DUR_SQL = """SELECT product_id, equipment_id, sum(EXTRACT(EPOCH FROM end_ts - in_ts)) AS dur,
                    min(CASE WHEN step_no = 3 THEN 1 END) AS is3 FROM _vis GROUP BY 1, 2"""
MAINT_SQL = """
SELECT c.product_id, e.equipment_id, EXTRACT(EPOCH FROM c.cutoff - m.ts) / 3600.0 AS h
FROM _cut c CROSS JOIN equipment e
CROSS JOIN LATERAL (SELECT max(ts) AS ts FROM maintenance_log m WHERE m.dataset_id = %(ds)s
                    AND m.equipment_id = e.equipment_id AND m.ts <= c.cutoff AND m.recorded_at <= c.cutoff) m
WHERE m.ts IS NOT NULL"""
ALERT_SQL = """
SELECT v.product_id, v.equipment_id, count(*) AS n,
       sum(EXTRACT(EPOCH FROM LEAST(COALESCE(a.end_ts, v.cutoff), v.cutoff, v.end_ts) - GREATEST(a.start_ts, v.in_ts))) AS dur
FROM _vis v JOIN alert a
  ON a.dataset_id = %(ds)s AND a.equipment_id = v.equipment_id
 AND a.start_ts <= v.cutoff AND a.detected_at <= v.cutoff
 AND a.start_ts < v.end_ts AND COALESCE(a.end_ts, v.cutoff) > v.in_ts
GROUP BY 1, 2"""


def _clean(x):
    if x is None:
        return None
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    return float(x) if not isinstance(x, str) else x


def _fill(n: int, expected: float) -> float | None:
    return min(1.0, n / expected) if expected > 0 else None


def _agg_rows(c, sql, ds, key_fn) -> dict:
    return {key_fn(r): r for r in c.execute(sql, {"ds": ds})}


def _compute(c, ds: str, fv: str, only: list[str] | None) -> dict[str, tuple]:
    """{product_id: (cutoff, features)}. c는 연 트랜잭션 연결."""
    # 방금 적재한 큰 테이블은 통계가 없어 해시 조인으로 가면 매우 느리다: 인덱스 중첩 루프로 고정
    c.execute("SET LOCAL enable_hashjoin = off")
    c.execute("SET LOCAL enable_mergejoin = off")
    c.execute(CUT_SQL, {"ds": ds, "fv": fv, "only": only})
    c.execute(VIS_SQL)
    c.execute("ANALYZE _cut")
    c.execute("ANALYZE _vis")
    names = feature_names()
    cuts = c.execute("SELECT product_id, cutoff, supplier_id, grade, shift FROM _cut").fetchall()
    feats = {r["product_id"]: dict.fromkeys(names) | {"supplier_id": r["supplier_id"], "grade": r["grade"] or "NA",
                                                    "shift": r["shift"], "step3_equipment": "NA"} for r in cuts}
    env = _agg_rows(c, ENV_SQL, ds, lambda r: (r["product_id"], r["equipment_id"], r["metric"]))
    proc = _agg_rows(c, PROC_SQL, ds, lambda r: (r["product_id"], r["equipment_id"], r["param"]))
    for r in c.execute(DUR_SQL):
        f, e, dur = feats[r["product_id"]], r["equipment_id"], float(r["dur"])
        k = eq_key(e)
        if r["is3"]:
            f["step3_equipment"] = e
        _fill_env(f, k, env, r["product_id"], e, dur)
        if e in P.PROCESS_PARAM:
            _fill_proc(f, k, proc, r["product_id"], e, dur)
        f[f"{k}_alert_n"], f[f"{k}_alert_s"] = 0.0, 0.0
    for r in c.execute(ALERT_SQL, {"ds": ds}):
        k = eq_key(r["equipment_id"])
        feats[r["product_id"]][f"{k}_alert_n"] = float(r["n"])
        feats[r["product_id"]][f"{k}_alert_s"] = max(0.0, float(r["dur"]))
    for r in c.execute(MAINT_SQL, {"ds": ds}):
        feats[r["product_id"]][f"{eq_key(r['equipment_id'])}_maint_h"] = float(r["h"])
    return {r["product_id"]: (r["cutoff"], {n: _clean(v) for n, v in feats[r["product_id"]].items()}) for r in cuts}


def _fill_env(f, k, env, pid, e, dur) -> None:
    for m in P.ENV_METRICS:
        r = env.get((pid, e, m))
        n, exp = (r["n"] if r else 0), dur / PERIOD[m]
        f[f"{k}_{m}_fill"] = _fill(n, exp)
        if r and n >= max(1.0, MIN_FILL * exp):
            f[f"{k}_{m}_mean"], f[f"{k}_{m}_max"] = r["mean"], r["mx"]


def _fill_proc(f, k, proc, pid, e, dur) -> None:
    par = P.PROCESS_PARAM[e][0]
    r = proc.get((pid, e, par))
    n, exp = (r["n"] if r else 0), dur / PERIOD[par]
    f[f"{k}_{par}_fill"] = _fill(n, exp)
    if r and n >= max(1.0, MIN_FILL * exp):
        f[f"{k}_{par}_mean"], f[f"{k}_{par}_std"], f[f"{k}_{par}_dev"] = r["mean"], r["sd"], r["dev"]


def build_snapshots(dataset_id: str, run=None, feature_version: str = FEATURE_VERSION,
                    only: list[str] | None = None) -> int:
    """아직 Snapshot이 없는 대상 제품의 Snapshot을 만든다 (불변, ON CONFLICT DO NOTHING). 반환: 새로 넣은 수."""
    with (run.fenced_tx() if run else db.tx()) as c:
        rows = _compute(c, dataset_id, feature_version, only)
        rid = run.run_id if run else None
        with c.cursor() as cur:
            cur.executemany(
                "INSERT INTO feature_snapshot (product_id, feature_version, cutoff_ts, features, job_run_id) "
                "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (product_id, feature_version) DO NOTHING",
                [(pid, feature_version, cut, Jsonb(f), rid) for pid, (cut, f) in rows.items()])
    log.info("snapshot %s %s: %d건", dataset_id, feature_version, len(rows))
    return len(rows)


def load_frame(dataset_id: str, feature_version: str = FEATURE_VERSION, labeled: bool = True,
               conn=None) -> pd.DataFrame:
    """snapshot_id, product_id, lot_id, lot_first_ts, cutoff_ts, [label], 사전 순서의 Feature 열."""
    label = "JOIN v_training_label t ON t.product_id = s.product_id AND t.dataset_id = p.dataset_id" if labeled else ""
    sel = ", t.label" if labeled else ""
    sql = f"""SELECT s.snapshot_id, s.product_id, p.lot_id, s.cutoff_ts, s.features{sel}
              FROM feature_snapshot s JOIN product p ON p.product_id = s.product_id {label}
              WHERE p.dataset_id = %s AND s.feature_version = %s ORDER BY s.cutoff_ts, s.product_id"""
    with (db.tx() if conn is None else _Wrap(conn)) as c:
        rows = c.execute(sql, (dataset_id, feature_version)).fetchall()
        first = {r["lot_id"]: r["t"].timestamp() for r in c.execute(
            "SELECT lot_id, min(created_at) AS t FROM product WHERE dataset_id = %s GROUP BY lot_id", (dataset_id,))}
    names = feature_names()
    df = pd.DataFrame([{n: r["features"].get(n) for n in names} for r in rows], columns=names)
    meta = pd.DataFrame([{k: r[k] for k in ("snapshot_id", "product_id", "lot_id", "cutoff_ts")}
                         | ({"label": r["label"]} if labeled else {}) for r in rows])
    out = pd.concat([meta, df], axis=1)
    out["lot_first_ts"] = out["lot_id"].map(first)
    for n in names:
        if n not in CAT_FEATURES:
            out[n] = pd.to_numeric(out[n], errors="coerce")
    return out


class _Wrap:
    def __init__(self, c): self.c = c
    def __enter__(self): return self.c
    def __exit__(self, *a): return False


if __name__ == "__main__":
    import argparse
    logging.basicConfig(level=logging.INFO)
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-id")
    ap.add_argument("--write-docs", action="store_true")
    a = ap.parse_args()
    if a.write_docs:
        write_docs()
    if a.dataset_id:
        build_snapshots(a.dataset_id)
