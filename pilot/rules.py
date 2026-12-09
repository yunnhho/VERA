"""룰/SPC 판정 (설계서 4.2). 실시간(P1)과 일괄 적재(생성기·P3)가 같은 코드를 쓴다.

- SPEC   : 규격 한계(config/rules.toml) 이탈
- CL3S   : 관리 한계(평균 ± 3σ, 데이터셋 A로 산출) 이탈
- RUN8   : 평균 한쪽에 연속 8점
연속으로 위반한 표본 구간이 Alert 하나다. start_ts = 첫 위반 표본, end_ts = 위반이 끝난 첫 정상 표본.
환경 이상은 제품 NG가 아니라 Alert로만 기록한다.
"""
from __future__ import annotations

import json
import math
import tomllib
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from pilot.config import ROOT

RULE_VERSION = "rules-v1"
RUN_LENGTH = 8
SPEC_PATH = ROOT / "config" / "rules.toml"
CONTROL_PATH = ROOT / "var" / "models" / "control_limits.json"


@dataclass(frozen=True)
class Limits:
    spec_lo: float | None = None
    spec_hi: float | None = None
    mean: float | None = None
    sigma: float | None = None


@lru_cache(maxsize=1)
def spec_limits() -> dict[str, tuple[float, float]]:
    with SPEC_PATH.open("rb") as f:
        return {k: (v["lo"], v["hi"]) for k, v in tomllib.load(f)["spec"].items()}


def control_limits(path: Path = CONTROL_PATH) -> dict[str, dict]:
    """{"equipment|metric": {"mean":..,"sigma":..}}. 아직 산출 전이면 빈 dict (SPEC만 동작)."""
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def limits_for(equipment_id: str, metric: str, control: dict[str, dict]) -> Limits:
    lo, hi = spec_limits().get(metric, (None, None))
    c = control.get(f"{equipment_id}|{metric}", {})
    return Limits(lo, hi, c.get("mean"), c.get("sigma"))


def compute_control_limits(series: dict[tuple[str, str], list[float]]) -> dict[str, dict]:
    """데이터셋 A의 (equipment, metric)별 값으로 평균과 표준편차를 구한다."""
    out = {}
    for (eq, metric), xs in series.items():
        xs = [x for x in xs if x is not None and not math.isnan(x)]
        if len(xs) < 30:
            continue
        m = sum(xs) / len(xs)
        sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))
        out[f"{eq}|{metric}"] = {"mean": m, "sigma": sd, "n": len(xs)}
    return out


@dataclass
class Event:
    """'open'이면 start_ts, 'close'면 end_ts가 의미 있다. detected_at은 판정한 표본의 인지 시각."""
    kind: str               # open | close
    rule: str
    ts: datetime
    detected_at: datetime


@dataclass
class _RuleState:
    open_since: datetime | None = None


@dataclass
class AlertTracker:
    """(equipment, metric) 하나의 시계열을 event_ts 순서로 받아 Alert 열림/닫힘을 낸다."""
    limits: Limits
    _states: dict[str, _RuleState] = field(default_factory=dict)
    _run_side: int = 0
    _run_len: int = 0
    _run_start: datetime | None = None

    def feed(self, event_ts: datetime, value: float | None, received_ts: datetime) -> list[Event]:
        if value is None or math.isnan(value):
            return []
        violations = self._violations(event_ts, value)
        events: list[Event] = []
        for rule in ("SPEC", "CL3S", "RUN8"):
            st = self._states.setdefault(rule, _RuleState())
            start = violations.get(rule)
            if start is not None and st.open_since is None:
                st.open_since = start
                events.append(Event("open", rule, start, received_ts))
            elif start is None and st.open_since is not None:
                st.open_since = None
                events.append(Event("close", rule, event_ts, received_ts))
        return events

    def _violations(self, ts: datetime, v: float) -> dict[str, datetime]:
        lim, out = self.limits, {}
        if (lim.spec_lo is not None and v < lim.spec_lo) or (lim.spec_hi is not None and v > lim.spec_hi):
            out["SPEC"] = ts
        if lim.mean is None or not lim.sigma:
            return out
        if abs(v - lim.mean) > 3 * lim.sigma:
            out["CL3S"] = ts
        side = 1 if v > lim.mean else -1 if v < lim.mean else 0
        if side != 0 and side == self._run_side:
            self._run_len += 1
        else:
            self._run_side, self._run_len, self._run_start = side, 1, ts
        if self._run_len >= RUN_LENGTH:
            out["RUN8"] = self._run_start
        return out
