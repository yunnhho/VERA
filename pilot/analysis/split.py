"""Lot 경계 분할 (설계서 4.3 v1.3/v1.4). 순수 함수: DB 없이 시험한다."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

TARGETS = (("train", 0.70), ("val", 0.15), ("test", 0.15))
RATIO_TOL = 0.05       # 목표 비율 +-5%p
NG_RATE_TOL = 0.30     # 구간 NG 비율이 전체 대비 +-30%


@dataclass(frozen=True)
class LotInfo:
    lot_id: str
    first_ts: float      # Lot 최초 생산 시각 (epoch 초)
    n: int               # 학습 대상 제품 수
    n_ng: int


@dataclass(frozen=True)
class SplitResult:
    lots: dict[str, tuple[str, ...]]
    counts: dict[str, int]
    ng_rates: dict[str, float]
    violations: tuple[str, ...]


def split_lots(lots: list[LotInfo]) -> SplitResult:
    """Lot을 최초 생산 시각순으로 놓고, 누적 제품 수가 70%·85%에 가장 가까운 Lot 경계에서 자른다."""
    ordered = sorted(lots, key=lambda x: (x.first_ts, x.lot_id))
    total = sum(x.n for x in ordered)
    cum, run = [], 0
    for x in ordered:
        run += x.n
        cum.append(run)
    cut1 = min(range(len(ordered)), key=lambda i: abs(cum[i] - 0.70 * total))
    cut2 = min(range(cut1 + 1, len(ordered)), key=lambda i: abs(cum[i] - 0.85 * total)) \
        if cut1 + 1 < len(ordered) else cut1
    parts = {"train": ordered[:cut1 + 1], "val": ordered[cut1 + 1:cut2 + 1], "test": ordered[cut2 + 1:]}
    counts = {k: sum(x.n for x in v) for k, v in parts.items()}
    ng = {k: sum(x.n_ng for x in v) for k, v in parts.items()}
    rates = {k: (ng[k] / counts[k] if counts[k] else float("nan")) for k in parts}
    overall = sum(ng.values()) / total if total else float("nan")
    bad = []
    for k, target in TARGETS:
        ratio = counts[k] / total if total else 0.0
        if abs(ratio - target) > RATIO_TOL:
            bad.append(f"{k} 비율 {ratio:.3f} (목표 {target}, 허용 +-{RATIO_TOL})")
        if not counts[k] or abs(rates[k] - overall) > NG_RATE_TOL * overall:
            bad.append(f"{k} NG 비율 {rates[k]:.4f} (전체 {overall:.4f}, 허용 +-{NG_RATE_TOL:.0%})")
    return SplitResult({k: tuple(x.lot_id for x in v) for k, v in parts.items()}, counts, rates, tuple(bad))


def manifest_of(res: SplitResult, meta: dict) -> tuple[dict, str]:
    """split_manifest.manifest(JSON)와 그 sha256. meta에는 시각 등 매번 달라지는 값을 넣지 않는다."""
    manifest = {"rule": "lot-boundary 70/15/15 by first production time", **meta,
                "lots": {k: list(v) for k, v in res.lots.items()}, "counts": res.counts}
    return manifest, hashlib.sha256(canonical(manifest).encode()).hexdigest()


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
