"""12장 분석 검수 집계: seed별 SHAP Top 3 패턴 검출, 라벨 셔플 대조군, 배치 시간, 재현성 hash.

합격 판정(분석 검수 실행 전 확정, 2026-12-09):
- 패턴 검출: 주 주입 변수(EQ-OVN-02 습도, config/scenario_b.toml 주입 1) 또는 그것이 든 상관 묶음이 SHAP 묶음 Top 3 안.
  나머지 주입 변수(SUP-C 등급, EQ-PRS-01 정비 경과)의 순위는 함께 보고한다.
- 대조군: 셔플 PR-AUC 평균이 기저 불량률 ±0.05 이내이고 최댓값이 원래 모델보다 낮음.
usage: python -m tools.acceptance_analysis_report B_s1 B_s2_adj B_s3 B_s4 B_s5
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from pilot import db
from pilot.config import ROOT

OUT = ROOT / "var" / "acceptance" / "analysis"
PRIMARY = re.compile(r"^ovn02_humidity")
OTHERS = {"supplier_grade": re.compile(r"^(grade|supplier)"), "prs01_maint": re.compile(r"^prs01_maint_h$")}


def group_rank(groups: list[dict], pat: re.Pattern) -> int | None:
    for i, g in enumerate(groups, 1):
        if any(pat.search(m) for m in [g["head"], *g.get("members", [])]):
            return i
    return None


def batch_seconds(ds: str) -> int | None:
    for line in (OUT / "summary.txt").read_text(encoding="utf-8").splitlines():
        m = re.search(rf"full_{ds} rc=0 sec=(\d+)", line)
        if m:
            return int(m.group(1))
    return None


def main(datasets: list[str]) -> None:
    rows = []
    with db.tx() as c:
        for ds in datasets:
            r = c.execute("""SELECT e.metrics FROM model_evaluation e JOIN model_registry m USING (model_id)
                             WHERE m.model_type = 'CATBOOST' AND m.train_dataset_id = %s AND e.split = 'test'
                             ORDER BY e.evaluated_at DESC LIMIT 1""", (ds,)).fetchone()
            if r is None:
                rows.append({"dataset": ds, "missing": True})
                continue
            m, groups = r["metrics"], r["metrics"]["shap_groups"]
            sc = m["shuffle_control"]
            prim = group_rank(groups, PRIMARY)
            rows.append({
                "dataset": ds, "pr_auc": m["pr_auc"], "base_rate": m["base_rate"], "recall": m["recall"],
                "precision": m["precision"], "top3_groups": [g["head"] for g in groups[:3]],
                "primary_humidity_rank": prim, "other_ranks": {k: group_rank(groups, p) for k, p in OTHERS.items()},
                "pattern_pass": prim is not None and prim <= 3,
                "shuffle_mean": sc["mean"], "shuffle_max": sc["max"],
                "shuffle_pass": sc["mean_within_tol"] and sc["max_below_original"],
                "batch_sec": batch_seconds(ds),
            })
    ok = [r for r in rows if not r.get("missing")]
    summary = {
        "seeds": rows,
        "pass": {
            "pattern_all_seeds": len(ok) == len(datasets) and all(r["pattern_pass"] for r in ok),
            "shuffle_control_all_seeds": len(ok) == len(datasets) and all(r["shuffle_pass"] for r in ok),
            "batch_<=30min_all_runs": all((r["batch_sec"] or 1e9) <= 1800 for r in ok),
        },
    }
    (OUT / "report.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
