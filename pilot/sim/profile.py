"""라인 L1의 설비·측정 항목·정상 분포. 실시간 시뮬레이터와 이력 생성기가 같이 쓴다."""
from __future__ import annotations

import math
from dataclasses import dataclass

ROUTE_VERSION = "R1"
LINE = "L1"
# step_no -> 후보 설비 (seed_master.sql의 route_step_equipment와 같다)
ROUTE: dict[int, tuple[str, ...]] = {
    1: ("EQ-MIX-01",), 2: ("EQ-PRS-01",), 3: ("EQ-OVN-01", "EQ-OVN-02"),
    4: ("EQ-CTG-01",), 5: ("EQ-INS-01",),
}
INSPECTION_STEP = 5
INSPECTION_EQUIPMENT = "EQ-INS-01"
EQUIPMENT = [e for eqs in ROUTE.values() for e in eqs]
SUPPLIERS = ["SUP-A", "SUP-B", "SUP-C"]
SHIFTS = ["A", "B", "C"]          # 06-14, 14-22, 22-06 (UTC 기준 단순화)

ENV_METRICS = ("temperature", "humidity", "dust", "vibration")
# 설비별 공정 파라미터 (set_value, actual 노이즈 sd)
PROCESS_PARAM: dict[str, tuple[str, float, float]] = {
    "EQ-MIX-01": ("mix_speed", 1200.0, 15.0),
    "EQ-PRS-01": ("press_pressure", 20.0, 0.35),
    "EQ-OVN-01": ("oven_temp", 180.0, 1.5),
    "EQ-OVN-02": ("oven_temp", 180.0, 1.5),
    "EQ-CTG-01": ("coating_speed", 12.0, 0.25),
}


@dataclass(frozen=True)
class EnvProfile:
    mean: float
    sd: float
    daily_amp: float      # 일주기 진폭 (최고점 14시)


ENV: dict[str, EnvProfile] = {
    "temperature": EnvProfile(23.0, 0.6, 2.0),
    "humidity": EnvProfile(45.0, 2.0, 4.0),
    "dust": EnvProfile(40.0, 8.0, 5.0),
    "vibration": EnvProfile(2.5, 0.3, 0.0),
}

# 공정 체류 시간(초). live는 시연용으로 압축한 값.
STEP_SECONDS_BULK = {1: 300, 2: 120, 3: 900, 4: 240, 5: 30}
STEP_SECONDS_LIVE = {1: 3, 2: 2, 3: 4, 4: 2, 5: 3}


def env_mean(metric: str, hour_utc: float) -> float:
    p = ENV[metric]
    return p.mean + p.daily_amp * math.sin((hour_utc - 8.0) / 24.0 * 2 * math.pi)


def shift_of(hour_utc: int) -> str:
    return SHIFTS[0] if 6 <= hour_utc < 14 else SHIFTS[1] if 14 <= hour_utc < 22 else SHIFTS[2]


def metric_topic(dataset_id: str, equipment_id: str, category: str) -> str:
    """factory/{dataset}/{line}/{equipment}/{category} (설계서 4.2)."""
    return f"factory/{dataset_id}/{LINE}/{equipment_id}/{category}"


def product_topic(dataset_id: str, event_type: str) -> str:
    """factory/{dataset}/{line}/product/{event_type} (설계서 4.1 v1.5)."""
    return f"factory/{dataset_id}/{LINE}/product/{event_type}"
