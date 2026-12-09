"""합성 이력 데이터 생성 (순수 로직, DB 없음). 같은 seed + 같은 설정이면 같은 결과.

생성 순서(난수 소비 순서)는 고정이다. B_SHUFFLE은 B와 같은 난수열을 쓰고 마지막에 라벨만 섞는다.
시각은 모두 정수 epoch 초(센서 수신은 ms)로 계산하고 마지막에 UTC timestamp로 바꾼다.
"""
from __future__ import annotations

import hashlib
import json
import tomllib
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from scipy.signal import lfilter

from pilot.analysis.split import LotInfo
from pilot.config import ROOT
from pilot.rules import RULE_VERSION, AlertTracker, limits_for
from pilot.sim import profile as P

GENERATOR_VERSION = "gen-v2"
EPOCH0 = int(datetime(2026, 1, 5, tzinfo=timezone.utc).timestamp())
SCENARIO_PATH = ROOT / "config" / "scenario_b.toml"
PRODUCT_INTERVAL_S = 40          # 제품 투입 간격. 설비는 배치형으로 보고 동시 처리 수를 제한하지 않는다
DAY_DEFAULTS = {"A": (14, 120), "B": (30, 270), "B_SHUFFLE": (30, 270)}
PERIOD_S = {"temperature": 10, "humidity": 10, "dust": 30, "vibration": 5}   # seed_master.sql과 같다
PROC_PERIOD_S = 5
DROP_P = 0.005                    # 무작위 측정 누락 (라벨과 무관)
LATE_P = 0.015                    # 늦게 도착하는 메시지 비율
LATE_RANGE_MS = (120_000, 3_600_000)
DELAY_MEAN_MS = 1500.0
ROUTE_VIOLATION_P = 0.003
MISSED_P, REVIEW_P, RESOLVE_P = 0.005, 0.03, 0.85
CLASSES = ("scratch", "dent", "stain", "bubble", "crack", "burr")
LOT_BLOCK = ([("SUP-A", "A")] * 5 + [("SUP-B", "A")] * 2 + [("SUP-B", "B")] * 2 +
             [("SUP-C", "C")] * 2 + [("SUP-C", "B")])       # 구간별 NG 비율 편차를 줄이는 층화
ENV_EQ = tuple(P.EQUIPMENT)
PROC_EQ = tuple(P.PROCESS_PARAM)
SYNTH_MODEL_ID = "synthetic-vision-v0"


@dataclass(frozen=True)
class GenConfig:
    kind: str
    seed: int
    dataset_id: str
    days: int
    per_day: int
    control: dict = field(default_factory=dict, hash=False)   # 관리 한계 {"eq|metric": {mean, sigma}}


@dataclass
class Generated:
    tables: dict[str, pd.DataFrame]
    dataset_params: dict
    lots: list[LotInfo]
    expected_counts: dict[str, int]
    series: dict = field(default_factory=dict)


def load_scenario() -> dict:
    with SCENARIO_PATH.open("rb") as f:
        return tomllib.load(f)


def _ts(sec) -> pd.DatetimeIndex:
    return pd.to_datetime(np.asarray(sec, dtype="int64"), unit="s", utc=True)


def _ts_ms(ms) -> pd.DatetimeIndex:
    return pd.to_datetime(np.asarray(ms, dtype="int64"), unit="ms", utc=True)


def _iso(sec: np.ndarray) -> list[str]:
    return [s + "Z" for s in np.datetime_as_string(sec.astype("datetime64[s]"), unit="s")]


_SALT = [0, 0]      # dataset_id에서 유도: seed가 같아도 데이터셋끼리 msg_id가 겹치지 않게 한다


def _uuids(rng: np.random.Generator, n: int) -> list[str]:
    a = rng.integers(0, 2**62, size=(n, 2))
    out = []
    for hi, lo in a.tolist():
        h = f"{hi ^ _SALT[0]:016x}{lo ^ _SALT[1]:016x}"
        out.append(f"{h[:8]}-{h[8:12]}-4{h[13:16]}-8{h[17:20]}-{h[20:32]}")
    return out


def _delay_ms(rng: np.random.Generator, n: int) -> np.ndarray:
    normal = rng.exponential(DELAY_MEAN_MS, n).astype("int64")
    late = rng.integers(LATE_RANGE_MS[0], LATE_RANGE_MS[1], n)
    return np.where(rng.random(n) < LATE_P, late, normal)


def _ar1(rng: np.random.Generator, n: int, sd: float, phi: float = 0.9) -> np.ndarray:
    return lfilter([1.0], [1.0, -phi], rng.normal(0.0, sd * np.sqrt(1 - phi ** 2), n))


# ---------------------------------------------------------------- 일정·제품
def _schedule(rng: np.random.Generator, cfg: GenConfig) -> dict:
    start, lot, day, lots = [], [], [], []
    queue: list[tuple[str, str]] = []
    for d in range(cfg.days):
        n_day = max(1, int(cfg.per_day * rng.uniform(0.9, 1.1)))
        ws = d * 86400 + int(rng.integers(0, 19 * 3600))
        sizes, left = [], n_day
        while left > 0:
            s = min(int(rng.integers(30, 61)), left)
            sizes.append(s)
            left -= s
        for s in sizes:
            if not queue:                    # 12개 Lot 블록마다 공급업체·등급 비율을 고정하고 순서만 섞는다
                queue = [LOT_BLOCK[i] for i in rng.permutation(len(LOT_BLOCK))]
            sup, grade = queue.pop()
            lots.append((sup, grade))
            lot += [len(lots) - 1] * s
        start += (EPOCH0 + ws + np.arange(n_day) * PRODUCT_INTERVAL_S + rng.integers(0, 5, n_day)).tolist()
        day += [d] * n_day
    return {"start": np.array(start, "int64"), "lot": np.array(lot), "day": np.array(day), "lots": lots}


def _steps(rng: np.random.Generator, start: np.ndarray) -> dict:
    n = len(start)
    base = np.array([P.STEP_SECONDS_BULK[k] for k in range(1, 6)])
    dwell = base + np.round(base * rng.uniform(-0.05, 0.05, (n, 5))).astype("int64")
    gap = rng.integers(0, 3, (n, 4))
    in_s = np.zeros((n, 5), "int64")
    out_s = np.zeros((n, 5), "int64")
    in_s[:, 0] = start
    for k in range(5):
        out_s[:, k] = in_s[:, k] + dwell[:, k]
        if k < 4:
            in_s[:, k + 1] = out_s[:, k] + gap[:, k]
    eq = np.empty((n, 5), dtype=object)
    for k in range(5):
        eq[:, k] = P.ROUTE[k + 1][0]
    eq[:, 2] = np.where(rng.random(n) < 0.5, "EQ-OVN-01", "EQ-OVN-02")
    violation = rng.random(n) < ROUTE_VIOLATION_P
    valid = np.ones((n, 5), bool)
    valid[violation, 3] = False                     # 도장 공정 누락 = 필수 공정 누락
    return {"in": in_s, "out": out_s, "eq": eq, "valid": valid, "violation": violation,
            "cap_off": rng.integers(3, 21, n)}


# ---------------------------------------------------------------- 센서
def _episodes(rng: np.random.Generator, ws: int, we: int, sc: dict) -> list[tuple[int, int]]:
    h = sc["humidity_episode"]
    out = []
    for _ in range(h["episodes_per_day"]):
        dur = int(rng.integers(h["duration_min"][0], h["duration_min"][1] + 1)) * 60
        s = int(rng.integers(ws + 600, max(ws + 601, we - dur - 600)))
        out.append((s, s + dur))
    return out


def _env_values(rng, g: np.ndarray, eq: str, bump: np.ndarray | None) -> dict[str, np.ndarray]:
    hour = (g % 86400) / 3600.0
    vals = {}
    for metric in P.ENV_METRICS:
        pr = P.ENV[metric]
        mean = pr.mean + pr.daily_amp * np.sin((hour - 8.0) / 24.0 * 2 * np.pi)
        v = mean + _ar1(rng, len(g), 0.7 * pr.sd) + rng.normal(0.0, 0.7 * pr.sd, len(g))
        if bump is not None and metric == "humidity":
            v = v + bump
        vals[metric] = np.round(v, 3)
    return vals


def _bump(g: np.ndarray, eps: list[tuple[int, int]], amp: float, ramp_s: int) -> np.ndarray:
    b = np.zeros(len(g))
    for s, e in eps:
        b = np.maximum(b, amp * np.clip(np.minimum(g - s, e - g) / ramp_s, 0.0, 1.0))
    return b


class _Sink:
    """메시지·측정값·알림 조각을 모은다."""

    def __init__(self, cfg: GenConfig):
        self.cfg = cfg
        self.msg: list[tuple] = []
        self.sensor: list[pd.DataFrame] = []
        self.proc: list[pd.DataFrame] = []
        self.alerts: list[tuple] = []
        self.series: dict[tuple[str, str], list[float]] = {}    # 관리 한계 산출용

    def add_stream(self, rng, g, eq, category, metrics, payloads_fn, ids, recv_ms, keep):
        """metrics: {name: (mask_on_g, values)}. payloads_fn(i) -> 정규화 JSON 조각(metrics 부분)."""
        ds = self.cfg.dataset_id
        topic = P.metric_topic(ds, eq, category)
        ts_iso = _iso(g)
        idx = np.nonzero(keep)[0].tolist()
        for i in idx:
            body = f'{{"metrics":{payloads_fn(i)},"msg_id":"{ids[i]}","ts":"{ts_iso[i]}"}}'
            self.msg.append((ids[i], topic, body, int(g[i]) * 1000, int(recv_ms[i])))


def _alert_feed(sink: _Sink, eq: str, metric: str, g: np.ndarray, vals: np.ndarray,
                recv_ms: np.ndarray, keep: np.ndarray, control: dict) -> None:
    tr = AlertTracker(limits_for(eq, metric, control))
    open_alert: dict[str, int] = {}
    ds = sink.cfg.dataset_id
    last = None
    for ts_s, v, r in zip(g[keep].tolist(), vals[keep].tolist(), recv_ms[keep].tolist()):
        ts = datetime.fromtimestamp(ts_s, timezone.utc)
        rc = datetime.fromtimestamp(r / 1000, timezone.utc)
        last = (ts, rc)
        for e in tr.feed(ts, v, rc):
            if e.kind == "open":
                open_alert[e.rule] = len(sink.alerts)
                sink.alerts.append([ds, eq, metric, e.rule, RULE_VERSION, e.ts, None, e.detected_at])
            else:
                sink.alerts[open_alert.pop(e.rule)][6] = e.ts
    for rule, i in open_alert.items():                  # 생산 구간이 끝나면 Alert도 닫는다
        sink.alerts[i][6] = last[0]


def _sensors(rng, cfg, sched, steps, sc, inject, control) -> tuple[_Sink, dict]:
    sink = _Sink(cfg)
    ds = cfg.dataset_id
    hum_t, hum_v = [], []
    ep_log = []
    for d in range(cfg.days):
        sel = np.nonzero(sched["day"] == d)[0]
        ws = int(sched["start"][sel].min())
        we = int(steps["out"][sel].max()) + 60
        g = np.arange(ws - ws % 5, we, 5, dtype="int64")
        eps = _episodes(rng, ws, we, sc) if inject else []
        ep_log += eps
        for eq in ENV_EQ:
            bump = _bump(g, eps, sc["humidity_episode"]["amplitude"], sc["humidity_episode"]["ramp_min"] * 60) \
                if inject and eq == sc["humidity_episode"]["equipment"] else None
            vals = _env_values(rng, g, eq, bump)
            if inject and bump is not None:
                m10 = g % 10 == 0
                hum_t.append(g[m10]); hum_v.append(vals["humidity"][m10])
            elif eq == "EQ-OVN-02":
                m10 = g % 10 == 0
                hum_t.append(g[m10]); hum_v.append(vals["humidity"][m10])
            _emit_env(rng, sink, g, eq, vals, control)
        for eq in PROC_EQ:
            _emit_proc(rng, sink, g, eq, control)
    return sink, {"hum_t": np.concatenate(hum_t), "hum_v": np.concatenate(hum_v), "episodes": ep_log}


def _emit_env(rng, sink: _Sink, g, eq, vals, control) -> None:
    n = len(g)
    keep = rng.random(n) >= DROP_P
    recv = g * 1000 + _delay_ms(rng, n)
    ids = _uuids(rng, n)
    on = {"temperature": g % 10 == 0, "humidity": g % 10 == 0, "dust": g % 30 == 0,
          "vibration": np.ones(n, bool)}
    cols = {m: vals[m].tolist() for m in vals}
    m10, m30 = (g % 10 == 0).tolist(), (g % 30 == 0).tolist()

    def body(i):
        d, h, t, v = cols["dust"], cols["humidity"], cols["temperature"], cols["vibration"]
        if m30[i]:
            return f'{{"dust":{d[i]!r},"humidity":{h[i]!r},"temperature":{t[i]!r},"vibration":{v[i]!r}}}'
        if m10[i]:
            return f'{{"humidity":{h[i]!r},"temperature":{t[i]!r},"vibration":{v[i]!r}}}'
        return f'{{"vibration":{v[i]!r}}}'

    sink.add_stream(rng, g, eq, "env", None, body, ids, recv, keep)
    ids_a = np.array(ids, dtype=object)
    for metric in P.ENV_METRICS:
        sel = keep & on[metric]
        sink.sensor.append(pd.DataFrame({
            "msg_id": ids_a[sel], "metric": metric, "dataset_id": sink.cfg.dataset_id, "equipment_id": eq,
            "event_ts": _ts(g[sel]), "received_ts": _ts_ms(recv[sel]), "value": vals[metric][sel],
            "quality_flag": "OK"}))
        s2 = on[metric]
        sink.series.setdefault((eq, metric), []).extend(vals[metric][keep & s2].tolist())
        _alert_feed(sink, eq, metric, g, vals[metric], recv, keep & s2, control)


def _emit_proc(rng, sink: _Sink, g, eq, control) -> None:
    param, set_v, sd = P.PROCESS_PARAM[eq]
    n = len(g)
    actual = np.round(set_v + rng.normal(0.0, sd, n), 3)
    keep = rng.random(n) >= DROP_P
    recv = g * 1000 + _delay_ms(rng, n)
    ids = _uuids(rng, n)
    a = actual.tolist()
    sink.add_stream(rng, g, eq, "process", None,
                    lambda i: f'{{"{param}":{{"actual":{a[i]!r},"set":{set_v!r}}}}}', ids, recv, keep)
    ids_a = np.array(ids, dtype=object)
    sink.proc.append(pd.DataFrame({
        "msg_id": ids_a[keep], "param": param, "dataset_id": sink.cfg.dataset_id, "equipment_id": eq,
        "event_ts": _ts(g[keep]), "received_ts": _ts_ms(recv[keep]), "set_value": set_v,
        "actual_value": actual[keep], "quality_flag": "OK"}))
    sink.series.setdefault((eq, param), []).extend(actual[keep].tolist())
    _alert_feed(sink, eq, param, g, actual, recv, keep, control)


# ---------------------------------------------------------------- 정비
def _maintenance(rng, cfg, t_end: int) -> pd.DataFrame:
    rows = []
    for eq in ENV_EQ:
        t = EPOCH0 - int(rng.integers(0, 100)) * 3600
        while t < t_end:
            lag = int(rng.exponential(2 * 3600))
            if rng.random() < 0.05:
                lag += int(rng.integers(86400, 3 * 86400))
            rows.append((cfg.dataset_id, eq, t, t + lag, "PM"))
            t += int(rng.integers(40, 101)) * 3600
    df = pd.DataFrame(rows, columns=["dataset_id", "equipment_id", "ts", "recorded_at", "type"])
    return df


# ---------------------------------------------------------------- 결과(불량)
def _outcomes(rng, cfg, sched, steps, sc, inject, hum, maint: pd.DataFrame) -> dict:
    n = len(sched["start"])
    b = sc["base"]
    lots = sched["lots"]
    parts = np.zeros((n, 4))                                    # base, humidity, supplier, maintenance
    parts[:, 0] = b["ng_rate"]
    he, sl, mt = sc["humidity_episode"], sc["supplier_lot"], sc["maintenance"]
    if inject:
        ov = steps["eq"][:, 2] == he["equipment"]
        lo = np.searchsorted(hum["hum_t"], steps["in"][:, 2], "left")
        hi = np.searchsorted(hum["hum_t"], steps["out"][:, 2], "right")
        cs = np.concatenate([[0.0], np.cumsum(hum["hum_v"])])
        mean = (cs[hi] - cs[lo]) / np.maximum(hi - lo, 1)
        parts[:, 1] = np.where(ov, np.clip(he["ng_slope"] * (mean - he["ng_threshold"]), 0, he["ng_cap"]), 0)
        lot_c = np.array([(s == sl["supplier"] and g == sl["grade"]) for s, g in lots])
        parts[:, 2] = np.where(lot_c[sched["lot"]], sl["ng_add"], 0.0)
        m = np.sort(maint[maint.equipment_id == mt["equipment"]]["ts"].to_numpy())
        idx = np.searchsorted(m, steps["in"][:, 1], "right") - 1
        elapsed = (steps["in"][:, 1] - m[np.maximum(idx, 0)]) / 3600.0
        parts[:, 3] = np.where(elapsed > mt["hours_threshold"], mt["ng_add"], 0.0)
    p = parts.sum(axis=1)
    ng = rng.random(n) < p
    pick = np.minimum((rng.random(n) * p)[:, None] >= np.cumsum(parts, axis=1), True).sum(axis=1)
    pick = np.minimum(pick, 3)
    base_cls = np.array(b["base_classes"], dtype=object)[rng.integers(0, len(b["base_classes"]), n)]
    cls = np.where(pick == 1, he["defect_class"], np.where(pick == 2, sl["defect_class"],
                   np.where(pick == 3, mt["defect_class"], base_cls)))
    return {"ng": ng, "cls": cls, "p": p, "parts": parts}


# ---------------------------------------------------------------- 조립
def generate(cfg: GenConfig) -> Generated:
    rng = np.random.default_rng(cfg.seed)
    dig = hashlib.sha256(cfg.dataset_id.encode()).digest()
    _SALT[0], _SALT[1] = (int.from_bytes(dig[:8], "big") >> 2, int.from_bytes(dig[8:16], "big") >> 2)
    inject = cfg.kind != "A"
    sc = load_scenario()
    ds = cfg.dataset_id
    sched = _schedule(rng, cfg)
    n = len(sched["start"])
    steps = _steps(rng, sched["start"])
    t_end = int(steps["out"].max()) + 3600
    sink, hum = _sensors(rng, cfg, sched, steps, sc, inject, cfg.control)
    maint = _maintenance(rng, cfg, t_end)
    out = _outcomes(rng, cfg, sched, steps, sc, inject, hum, maint)
    pid = np.array([f"{ds}-P{i:06d}" for i in range(n)], dtype=object)
    ins = _inspection_draws(rng, n)
    ev_ids = _uuids(rng, n * 12)
    job_ids = _uuids(rng, n)
    ng, cls = out["ng"], out["cls"]
    if cfg.kind == "B_SHUFFLE":                              # 라벨 셔플 대조군: 마지막 난수 소비
        perm = rng.permutation(n)
        ng, cls = ng[perm], cls[perm]
    return _assemble(cfg, sc, sched, steps, sink, maint, hum, out, pid, ins, ev_ids, job_ids, ng, cls)


def _inspection_draws(rng, n: int) -> dict:
    missed = rng.random(n) < MISSED_P
    review = ~missed & (rng.random(n) < REVIEW_P)
    resolved = review & (rng.random(n) < RESOLVE_P)
    return {"missed": missed, "review": review, "resolved": resolved,
            "size": rng.integers(80_000, 400_000, n), "bright": rng.uniform(90, 180, n),
            "blur": rng.uniform(40, 200, n), "box": rng.integers(10, 400, (n, 4)),
            "score": rng.uniform(0.7, 0.99, n), "rscore": rng.uniform(0.45, 0.6, n),
            "manual_lag": rng.integers(60, 601, n), "infer_ms": rng.integers(200, 900, n),
            "recv_ms": rng.integers(20, 1000, n * 12)}


def _product_events(cfg, steps, pid, ev_ids, sched, ins) -> pd.DataFrame:
    rows = []
    ds = cfg.dataset_id
    n = len(pid)
    k = 0
    for i in range(n):
        def add(etype, ts, **extra):
            nonlocal k
            eid = ev_ids[k]
            payload = {"dataset_id": ds, "event_id": eid, "event_type": etype, "product_id": pid[i],
                       "ts": datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **extra}
            body = json.dumps(payload, sort_keys=True, separators=(",", ":"))
            rows.append((eid, P.product_topic(ds, etype), body, ts * 1000, ts * 1000 + int(ins["recv_ms"][k])))
            k += 1
        add("created", int(sched["start"][i]))
        for s in range(5):
            if not steps["valid"][i, s]:
                continue
            e = steps["eq"][i, s]
            add("step_in", int(steps["in"][i, s]), equipment_id=e, step_no=s + 1)
            add("step_out", int(steps["out"][i, s]), equipment_id=e, step_no=s + 1)
        if not ins["missed"][i]:
            dw = datetime.fromtimestamp(int(steps["out"][i, 4]), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            add("inspect_arrived", int(steps["in"][i, 4]), equipment_id=P.INSPECTION_EQUIPMENT, dwell_end_ts=dw)
    return pd.DataFrame(rows, columns=["msg_id", "topic", "payload", "event_ms", "recv_ms"])


def _assemble(cfg, sc, sched, steps, sink, maint, hum, out, pid, ins, ev_ids, job_ids, ng, cls) -> Generated:
    ds, n = cfg.dataset_id, len(pid)
    T = {}
    lots = sched["lots"]
    lot_ids = [f"{ds}-L{i:04d}" for i in range(len(lots))]
    T["material_lot"] = pd.DataFrame({
        "lot_id": lot_ids, "dataset_id": ds, "supplier_id": [s for s, _ in lots], "grade": [g for _, g in lots],
        "params": [json.dumps({"index": i}) for i in range(len(lots))]})
    created = sched["start"]
    T["product"] = pd.DataFrame({
        "product_id": pid, "dataset_id": ds, "route_version_id": P.ROUTE_VERSION,
        "lot_id": np.array(lot_ids, dtype=object)[sched["lot"]], "line": P.LINE,
        "shift": [P.shift_of(int((t % 86400) // 3600)) for t in created.tolist()],
        "route_violation": steps["violation"], "created_at": _ts(created)})
    rows = []
    for s in range(5):
        v = steps["valid"][:, s]
        rows.append(pd.DataFrame({
            "product_id": pid[v], "equipment_id": steps["eq"][v, s], "step_no": s + 1, "visit_seq": 1,
            "status": "DONE", "in_ts": _ts(steps["in"][v, s]), "out_ts": _ts(steps["out"][v, s]),
            "resume_count": 0}))
    T["product_process"] = pd.concat(rows, ignore_index=True).sort_values(
        ["product_id", "step_no"], kind="stable").reset_index(drop=True)
    pe = _product_events(cfg, steps, pid, ev_ids, sched, ins)
    msgs = pd.DataFrame(sink.msg, columns=["msg_id", "topic", "payload", "event_ms", "recv_ms"])
    allm = pd.concat([msgs, pe], ignore_index=True)
    T["mqtt_message"] = pd.DataFrame({
        "msg_id": allm.msg_id, "dataset_id": ds, "source": "BULK", "topic": allm.topic, "payload": allm.payload,
        "payload_hash": allm.payload.map(_sha), "event_ts": _ts_ms(allm.event_ms),
        "received_ts": _ts_ms(allm.recv_ms)})
    T["sensor_reading"] = pd.concat(sink.sensor, ignore_index=True)
    T["process_param"] = pd.concat(sink.proc, ignore_index=True)
    T["maintenance_log"] = maint.assign(ts=_ts(maint.ts), recorded_at=_ts(maint.recorded_at))
    T["alert"] = pd.DataFrame(sink.alerts, columns=[
        "dataset_id", "equipment_id", "metric", "rule", "rule_version", "start_ts", "end_ts", "detected_at"])
    _inspection_tables(T, cfg, sched, steps, pid, ins, job_ids, ng, cls)
    labeled = _labeled(ins, steps, ng)
    lot_info = _lot_infos(lot_ids, sched, labeled, ng)
    counts = {k: len(v) for k, v in T.items()}
    params = _dataset_params(cfg, sc, sched, hum, counts, labeled, ng, out)
    return Generated(T, params, lot_info, counts, sink.series)


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _labeled(ins, steps, ng) -> np.ndarray:
    """학습 라벨 대상: 최종 판정 있음, AI 촬영 있음, 경로 위반 없음."""
    final = ~ins["missed"] & (~ins["review"] | ins["resolved"])
    return final & ~steps["violation"]


def _lot_infos(lot_ids, sched, labeled, ng) -> list[LotInfo]:
    out = []
    for i, lid in enumerate(lot_ids):
        m = sched["lot"] == i
        first = float(sched["start"][m].min())
        out.append(LotInfo(lid, first, int((m & labeled).sum()), int((m & labeled & ng).sum())))
    return out


def _inspection_tables(T, cfg, sched, steps, pid, ins, job_ids, ng, cls) -> None:
    ds = cfg.dataset_id
    n = len(pid)
    cap = steps["in"][:, 4] + steps["cap_off"]
    dwell_end = steps["out"][:, 4]
    jobs = pd.DataFrame({
        "event_id": job_ids, "product_id": pid, "dataset_id": ds, "equipment_id": P.INSPECTION_EQUIPMENT,
        "state": np.where(ins["missed"], "MISSED", "DONE"),
        "error_code": np.where(ins["missed"], "DWELL_EXPIRED", None),
        "attempt_no": 1, "dwell_end_ts": _ts(dwell_end),
        "capture_started_at": _ts_ms(np.where(ins["missed"], 0, cap * 1000 - 500)),
        "frame_acquired_at": _ts(cap),
        "image_path": [f"synthetic://{ds}/{p}.jpg" for p in pid],
        "image_sha256": [_sha(f"synthetic://{ds}/{p}.jpg") for p in pid],
        "created_at": _ts(steps["in"][:, 4])})
    miss = ins["missed"]
    for c in ("capture_started_at", "frame_acquired_at", "image_path", "image_sha256"):
        jobs.loc[miss, c] = None
    T["inspection_job"] = jobs
    ok = ~miss
    result = np.where(ins["review"], "REVIEW", np.where(ng, "NG", "OK"))
    ai = pd.DataFrame({
        "product_id": pid, "dataset_id": ds, "method": "AI", "result": result,
        "is_final": result != "REVIEW", "image_path": jobs.image_path, "image_sha256": jobs.image_sha256,
        "image_size": ins["size"], "brightness": np.round(ins["bright"], 2), "blur_score": np.round(ins["blur"], 2),
        "model_id": SYNTH_MODEL_ID, "captured_at": _ts(cap),
        "inferred_at": _ts_ms(cap * 1000 + ins["infer_ms"]),
        "decided_at": _ts_ms(cap * 1000 + ins["infer_ms"])})[ok].reset_index(drop=True)
    T["inspection"] = ai
    man = ins["resolved"]
    dec = cap * 1000 + ins["infer_ms"] + ins["manual_lag"] * 1000
    T["inspection_manual"] = pd.DataFrame({
        "product_id": pid[man], "dataset_id": ds, "result": np.where(ng[man], "NG", "OK"),
        "operator": "op-synth", "reason": "synthetic manual review of REVIEW result",
        "decided_at": _ts_ms(dec[man])}).reset_index(drop=True)
    shown = ok & (ng | ins["review"])
    bx = ins["box"]
    T["defect"] = pd.DataFrame({
        "product_id": pid[shown], "class_name": np.where(ng, cls, "scratch")[shown],
        "x1": bx[shown, 0], "y1": bx[shown, 1], "x2": bx[shown, 0] + 20 + bx[shown, 2] % 80,
        "y2": bx[shown, 1] + 20 + bx[shown, 3] % 80,
        "score": np.where(ins["review"], np.round(ins["rscore"], 3), np.round(ins["score"], 3))[shown],
        "decision": np.where(ins["review"], "REVIEW", "NG")[shown]}).reset_index(drop=True)


def _dataset_params(cfg, sc, sched, hum, counts, labeled, ng, out) -> dict:
    return {
        "generator": {"version": GENERATOR_VERSION, "days": cfg.days, "per_day": cfg.per_day,
                      "product_interval_s": PRODUCT_INTERVAL_S, "epoch0": EPOCH0,
                      "note": "합성 이력. 이미지는 가짜 경로/sha (synthetic://)이며 실제 파일이 없다. "
                              "설비는 배치형으로 보고 동시 처리 수를 제한하지 않는다."},
        "rules": {"missing_p": DROP_P, "route_violation_p": ROUTE_VIOLATION_P, "missed_p": MISSED_P,
                  "review_p": REVIEW_P, "review_resolved_p": RESOLVE_P,
                  "missing_note": "측정 누락은 라벨과 무관한 무작위"},
        "receive_delay": {"normal": f"exponential(mean={DELAY_MEAN_MS} ms)",
                          "late": {"p": LATE_P, "uniform_ms": list(LATE_RANGE_MS)},
                          "note": "late 메시지는 이후 cutoff 뒤에 수신되도록 일부러 지연"},
        "scenario": sc if cfg.kind != "A" else {"base": sc["base"], "note": "A는 요인 주입 없음, 기저 불량률만"},
        "injected": ([] if cfg.kind == "A" else [
            {"variable": "humidity at EQ-OVN-02 during oven step (features: ovn02_humidity_*)",
             **sc["humidity_episode"]},
            {"variable": "supplier SUP-C grade C lot (features: supplier_id, grade)", **sc["supplier_lot"]},
            {"variable": "hours since last maintenance at EQ-PRS-01 (feature: prs01_maint_h)", **sc["maintenance"]}]),
        "label_shuffle": cfg.kind == "B_SHUFFLE",
        "counts": counts, "products": int(len(sched["start"])), "labeled": int(labeled.sum()),
        "ng_rate_labeled": float(ng[labeled].mean()) if labeled.any() else None,
        "humidity_episodes": len(hum["episodes"]),
        "control_limits_used": bool(cfg.control),
    }
