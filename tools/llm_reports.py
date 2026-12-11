"""12장 LLM 출력 검증: 리포트 20건 생성·검증 집계와 사람 검토용 문서.

CatBoost를 다시 학습하지 않고, 저장된 test 평가(model_evaluation)와 Snapshot으로 리포트 입력을 재구성해
같은 경로(report.generate_report)로 생성한다. 이미 있는 리포트를 포함해 데이터셋별 --per-dataset 건이 되게 채운다.
현재 PROMPT_VERSION 리포트만 센다. temperature 0이라 같은 입력은 같은 출력이므로 서로 다른 데이터셋 20개에 1건씩 만든다.
usage: python -m tools.llm_reports --per-dataset 1 B_s1 B_s2_adj B_s3 ... (20개)
결과: var/acceptance/llm/summary_<prompt_version>.json, docs/acceptance/llm_reports_for_review_<prompt_version>.md
"""
from __future__ import annotations

import argparse
import json
from collections import Counter

from pilot import db
from pilot.analysis import features, jobrun, report
from pilot.config import ROOT

OUT = ROOT / "var" / "acceptance" / "llm"
REVIEW_DOC = ROOT / "docs" / "acceptance" / f"llm_reports_for_review_{report.PROMPT_VERSION}.md"


def rebuild_result(ds: str) -> tuple[dict, object]:
    with db.tx() as c:
        m = c.execute("""SELECT m.model_id, m.feature_version, s.manifest, e.metrics
                         FROM model_registry m JOIN split_manifest s USING (split_manifest_id)
                         JOIN model_evaluation e ON e.model_id = m.model_id AND e.split = 'test'
                         WHERE m.model_type = 'CATBOOST' AND m.train_dataset_id = %s
                         ORDER BY m.created_at DESC LIMIT 1""", (ds,)).fetchone()
    df = features.load_frame(ds, m["feature_version"])
    test = df[df.lot_id.isin(set(m["manifest"]["lots"]["test"]))]
    result = {"model_id": m["model_id"], "dataset_id": ds, "feature_version": m["feature_version"],
              "test": m["metrics"], "snapshot_ids": df.snapshot_id.tolist(),
              "test_period": (test.cutoff_ts.min(), test.cutoff_ts.max())}
    return result, test


def existing(ds: str) -> int:
    with db.tx() as c:
        return c.execute("SELECT count(*) AS n FROM report WHERE dataset_id = %s AND prompt_version = %s",
                         (ds, report.PROMPT_VERSION)).fetchone()["n"]


def fill(ds: str, per_dataset: int) -> None:
    need = per_dataset - existing(ds)
    if need <= 0:
        return
    result, test = rebuild_result(ds)

    def job(run) -> dict:
        return {"reports": [report.generate_report(ds, result, test, run)["report_id"] for _ in range(need)]}
    jobrun.execute(f"llm-report:{ds}", job, {"dataset_id": ds, "count": need})


def summarize(datasets: list[str]) -> dict:
    with db.tx() as c:
        rows = c.execute("""SELECT report_id, dataset_id, fallback_used, raw_response IS NOT NULL AS raw_kept,
                                   md5(coalesce(raw_response, '')) AS raw_md5, validation_errors, body
                            FROM report WHERE dataset_id = ANY(%s) AND prompt_version = %s
                            ORDER BY report_id""", (datasets, report.PROMPT_VERSION)).fetchall()
    codes = Counter(e.get("code") for r in rows for e in (r["validation_errors"] or []))
    leaked = [r["report_id"] for r in rows if r["fallback_used"] and "템플릿" not in r["body"]]
    return {"prompt_version": report.PROMPT_VERSION, "n": len(rows),
            "distinct_raw": len({r["raw_md5"] for r in rows if not r["fallback_used"]}), "fallback": sum(r["fallback_used"] for r in rows),
            "raw_kept": sum(r["raw_kept"] for r in rows), "error_codes": dict(codes),
            "fallback_without_template_marker": leaked,
            "pass": len(rows) >= 20 and all(r["raw_kept"] for r in rows) and not leaked}, rows


def write_review_doc(rows: list[dict]) -> None:
    out = [f"# LLM 리포트 사람 검토 (설계서 12장 v1.4, {report.PROMPT_VERSION})", "",
           "각 리포트를 평가 기준표로 확인한다: ① 데이터와 일치 ② 인과 단정 없음 ③ 근거 참조 존재. 부적합 0건이 합격.", "",
           "| report_id | 데이터셋 | 템플릿 대체 | 원본 md5 | ① 일치 | ② 단정 없음 | ③ 근거 | 판정 |",
           "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    out += [f"| {r['report_id']} | {r['dataset_id']} | {'예' if r['fallback_used'] else '아니오'} | {r['raw_md5'][:8]} |  |  |  |  |"
            for r in rows]
    for r in rows:
        out += ["", f"## report {r['report_id']} ({r['dataset_id']})", "", r["body"]]
    REVIEW_DOC.write_text("\n".join(out) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-dataset", type=int, default=1)
    ap.add_argument("datasets", nargs="+")
    a = ap.parse_args()
    for ds in a.datasets:
        fill(ds, a.per_dataset)
    summary, rows = summarize(a.datasets)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"summary_{report.PROMPT_VERSION}.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    write_review_doc(rows)
    print(json.dumps(summary, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
