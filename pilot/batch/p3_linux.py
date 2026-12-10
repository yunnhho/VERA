# Linux(Ubuntu) 판: pilot/batch/p3.py 의 이식본. 배포 시 scripts/linux_apply.sh 가 원본 자리에 덮어쓴다.
"""P3 배치 프로세스 (설계서 3·4.3): APScheduler + job_run. 모든 Job은 job_run을 거친다.

  python -m pilot.batch.p3                       # 상주: LIVE 태깅 1분, 스냅샷+예측 10분, STALE 청소 1분
  python -m pilot.batch.p3 --once analysis-full --dataset-id B_s1 [--baseline-dataset-id A_s1]
  python -m pilot.batch.p3 --once tag-live | predict-live | stale-sweep
--once는 ProcessGuard(p3_batch)를 잡지 않는다 (상주 P3와 동시에 온디맨드 분석을 돌릴 수 있게).
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import timedelta

import psutil
from apscheduler.schedulers.background import BackgroundScheduler

from pilot.analysis import features, jobrun, models, report, tagging
from pilot.config import section
from pilot.proc import ProcessGuard, setup_logging

log = logging.getLogger("p3_batch")
LIVE = "LIVE"
TAG_EVERY_S, PREDICT_EVERY_S, SWEEP_EVERY_S, MISFIRE_S = 60, 600, 60, 30


def lower_priority() -> None:
    psutil.Process().nice(10)   # BelowNormal 상당


def job_tag_live(run) -> dict:
    return {"tagged": tagging.tag_alerts(section("line")["live_dataset_id"], recent=timedelta(hours=2), run=run)}


def job_predict_live(run) -> dict:
    ds = section("line")["live_dataset_id"]
    n_snap = features.build_snapshots(ds, run)
    model = models.latest_catboost(features.FEATURE_VERSION)
    if model is None:
        return {"snapshots": n_snap, "predictions": 0, "note": "feature_version이 맞는 성공한 CatBoost 모델 없음"}
    return {"snapshots": n_snap, "predictions": models.predict_new(ds, run, model), "model_id": model["model_id"]}


def job_stale_sweep(run) -> dict:
    return {"stale": jobrun.sweep_stale(requeue=False)}


def job_analysis_full(run) -> dict:
    """Feature -> (IF) -> CatBoost -> SHAP -> 리포트. 단계별 소요 시간을 반환한다."""
    ds, base = run.params["dataset_id"], run.params.get("baseline_dataset_id")
    t, out = time.time(), {}

    def lap(name: str) -> None:
        nonlocal t
        out.setdefault("seconds", {})[name] = round(time.time() - t, 1)
        t = time.time()

    t_all = t
    out["snapshots"] = features.build_snapshots(ds, run)
    lap("features")
    if base:
        features.build_snapshots(base, run)
        out["iforest"] = models.train_iforest(base, run)
        lap("baseline_features_iforest")
    res = models.train_catboost(ds, run)
    lap("catboost_shap_shuffle")
    test_lots = set(res["manifest"]["lots"]["test"])
    df = features.load_frame(ds)
    rep = report.generate_report(ds, res, df[df.lot_id.isin(test_lots)], run)
    lap("report")
    out["analysis_seconds_before_report"] = round(sum(v for k, v in out["seconds"].items() if k != "report"), 1)
    out["total_seconds"] = round(time.time() - t_all, 1)
    out["model_id"], out["report_id"], out["fallback_used"] = res["model_id"], rep["report_id"], rep["fallback_used"]
    out["report_errors"] = rep["errors"]
    out["shap_top"] = res["test"]["shap_ranking"][:8]
    out["shap_groups"] = res["test"]["shap_groups"][:6]
    out["test"] = {k: res["test"][k] for k in ("pr_auc", "recall", "precision", "confusion", "base_rate",
                                                "shuffle_control", "split_counts", "split_ng_rates")}
    return out


JOBS = {"tag-live": job_tag_live, "predict-live": job_predict_live, "stale-sweep": job_stale_sweep,
        "analysis-full": job_analysis_full}


def run_job(name: str, params: dict | None = None):
    job_name = f"{name}:{params['dataset_id']}" if name == "analysis-full" else name
    return jobrun.execute(job_name, JOBS[name], params)


def _safe(name: str):
    def go() -> None:
        try:
            run_job(name)
        except Exception:
            log.exception("%s 실패", name)
    return go


def serve() -> None:
    setup_logging("p3_batch")
    lower_priority()
    with ProcessGuard("p3_batch") as g:
        sch = BackgroundScheduler(timezone="UTC")
        for name, every in (("tag-live", TAG_EVERY_S), ("predict-live", PREDICT_EVERY_S),
                            ("stale-sweep", SWEEP_EVERY_S)):
            sch.add_job(_safe(name), "interval", seconds=every, id=name, max_instances=1, coalesce=True,
                        misfire_grace_time=MISFIRE_S)
        sch.start()
        g.ready()
        while not g.stop.wait(1.0):
            pass
        sch.shutdown(wait=False)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", choices=sorted(JOBS))
    ap.add_argument("--dataset-id")
    ap.add_argument("--baseline-dataset-id")
    a = ap.parse_args(argv)
    if not a.once:
        serve()
        return 0
    setup_logging("p3_batch_once")
    lower_priority()
    params = {"dataset_id": a.dataset_id, "baseline_dataset_id": a.baseline_dataset_id} \
        if a.once == "analysis-full" else None
    if a.once == "analysis-full" and not a.dataset_id:
        ap.error("analysis-full에는 --dataset-id 필요")
    out = run_job(a.once, params)
    print(json.dumps(out, ensure_ascii=False, default=str, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
