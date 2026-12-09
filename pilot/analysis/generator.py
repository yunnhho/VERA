"""이력 데이터셋 생성·적재 CLI.

  python -m pilot.analysis.generator --kind A|B|B_SHUFFLE --seed N [--days D] [--per-day K]
                                     [--dataset-id ID] [--dry-run-hash]
  python -m pilot.analysis.generator control-limits --dataset-id A_s1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
import time
from dataclasses import replace

import pandas as pd

from pilot import db, rules
from pilot.analysis import loader
from pilot.analysis.simdata import DAY_DEFAULTS, GenConfig, Generated, generate
from pilot.analysis.split import canonical, manifest_of, split_lots
from pilot.rules import compute_control_limits

log = logging.getLogger("generator")
HASH_CHUNK = 200_000


def dataset_hash(gen: Generated) -> tuple[str, str]:
    """(전체 hash, split manifest hash). 데이터 전 테이블 + dataset.params + manifest."""
    res = split_lots(gen.lots)
    _, mh = manifest_of(res, {"dataset": "x"})
    h = hashlib.sha256()
    h.update(canonical(gen.dataset_params).encode())
    for name in sorted(gen.tables):
        df: pd.DataFrame = gen.tables[name]
        h.update(name.encode())
        for i in range(0, len(df), HASH_CHUNK):
            h.update(df.iloc[i:i + HASH_CHUNK].to_csv(index=False).encode())
    h.update(mh.encode())
    return h.hexdigest(), mh


def make_config(kind: str, seed: int, days: int | None, per_day: int | None, dataset_id: str | None,
                control: dict) -> GenConfig:
    d, p = DAY_DEFAULTS[kind]
    return GenConfig(kind, seed, dataset_id or f"{kind}_s{seed}", days or d, per_day or p, control)


def control_for(kind: str) -> dict:
    """B/B_SHUFFLE는 A로 산출해 저장한 관리 한계를 쓴다. A는 자기 값으로 (generate_a_control)."""
    if kind == "A":
        return {}
    c = rules.control_limits()
    if not c:
        raise SystemExit("관리 한계 없음: 먼저 `generator control-limits --dataset-id <A>` 실행")
    return c


def generate_with_control(cfg: GenConfig) -> Generated:
    """A는 1차 생성(SPEC만)으로 관리 한계를 구해 2차 생성에 적용한다 (A 자신의 기준선)."""
    if cfg.kind != "A" or cfg.control:
        return generate(cfg)
    first = generate(cfg)
    ctl = compute_control_limits(first.series)
    return generate(GenConfig(cfg.kind, cfg.seed, cfg.dataset_id, cfg.days, cfg.per_day, ctl))


MAX_SPLIT_TRIES = 10


def generate_balanced(cfg: GenConfig) -> Generated:
    """Lot 경계 분할의 비율·NG 비율 허용 범위(설계서 4.3-3, v1.4)를 만족할 때까지 생성 파라미터를 조정한다.

    조정은 결정적이다: 시도 k>0은 난수 seed를 seed*1000+k로 바꾼다. dataset.seed는 사용자 seed 그대로이고,
    실제 생성 seed와 거부된 시도의 위반 내용은 dataset.params.split_adjust에 남는다. 같은 seed면 같은 결과다.
    """
    rejected = []
    for k in range(MAX_SPLIT_TRIES):
        c = cfg if k == 0 else replace(cfg, seed=cfg.seed * 1000 + k)
        gen = generate_with_control(c)
        bad = split_lots(gen.lots).violations
        if not bad:
            gen.dataset_params["split_adjust"] = {"attempt": k, "generation_seed": c.seed, "rejected": rejected}
            return gen
        log.warning("분할 허용 범위 위반 (seed %s): %s -> 생성 파라미터 조정", c.seed, bad)
        rejected.append({"generation_seed": c.seed, "violations": bad})
    raise SystemExit(f"{MAX_SPLIT_TRIES}회 조정해도 분할 허용 범위를 만족하지 못함: {rejected[-1]}")


def control_limits_cmd(dataset_id: str) -> None:
    series: dict[tuple[str, str], list[float]] = {}
    with db.tx() as c:
        for r in c.execute("SELECT equipment_id, metric, value FROM sensor_reading WHERE dataset_id = %s "
                           "AND value IS NOT NULL ORDER BY equipment_id, metric, event_ts", (dataset_id,)):
            series.setdefault((r["equipment_id"], r["metric"]), []).append(r["value"])
        for r in c.execute("SELECT equipment_id, param, actual_value FROM process_param WHERE dataset_id = %s "
                           "AND actual_value IS NOT NULL ORDER BY equipment_id, param, event_ts", (dataset_id,)):
            series.setdefault((r["equipment_id"], r["param"]), []).append(r["actual_value"])
    out = compute_control_limits(series)
    rules.CONTROL_PATH.parent.mkdir(parents=True, exist_ok=True)
    rules.CONTROL_PATH.write_text(json.dumps(out, indent=1, sort_keys=True), encoding="utf-8")
    log.info("관리 한계 %d건 -> %s", len(out), rules.CONTROL_PATH)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["control-limits"]:
        ap = argparse.ArgumentParser()
        ap.add_argument("cmd")
        ap.add_argument("--dataset-id", required=True)
        control_limits_cmd(ap.parse_args(argv).dataset_id)
        return 0
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", required=True, choices=["A", "B", "B_SHUFFLE"])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--days", type=int)
    ap.add_argument("--per-day", type=int)
    ap.add_argument("--dataset-id")
    ap.add_argument("--dry-run-hash", action="store_true")
    a = ap.parse_args(argv)
    cfg = make_config(a.kind, a.seed, a.days, a.per_day, a.dataset_id, control_for(a.kind))
    t0 = time.time()
    gen = generate_balanced(cfg)
    log.info("생성 %.1fs 건수 %s", time.time() - t0, gen.expected_counts)
    full, mh = dataset_hash(gen)
    log.info("dataset hash %s split manifest hash %s", full, mh)
    print(json.dumps({"dataset_id": cfg.dataset_id, "hash": full, "manifest_hash": mh}))
    if a.dry_run_hash:
        return 0
    conn = db.connect()
    try:
        with conn.transaction():
            counts = loader.load(conn, cfg, gen)
    finally:
        conn.close()
    log.info("적재 완료 %.1fs 건수 일치 %s", time.time() - t0, counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
