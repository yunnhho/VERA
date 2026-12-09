"""CatBoost(NG 이진 분류) + Isolation Forest 학습·평가·등록 (설계서 4.3, 12장 분석 행)."""
from __future__ import annotations

import hashlib
import importlib.metadata as md
import json
import logging
import subprocess
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from catboost import CatBoostClassifier
from psycopg.types.json import Jsonb
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score, precision_recall_curve

from pilot import db
from pilot.analysis import explain, features
from pilot.analysis.split import LotInfo, manifest_of, split_lots
from pilot.config import ROOT, section

log = logging.getLogger(__name__)
SEED = 20260105
TARGET_RECALL = 0.80
SHUFFLE_RUNS = 20
SHUFFLE_BASE_TOL = 0.05
IF_PERCENTILE = 99.0
CB_PARAMS = {"iterations": 600, "depth": 6, "learning_rate": 0.05, "auto_class_weights": "Balanced",
             "early_stopping_rounds": 50, "eval_metric": "AUC", "thread_count": 8, "allow_writing_files": False}
SHUFFLE_PARAMS = {"iterations": 150, "depth": 6, "learning_rate": 0.08, "auto_class_weights": "Balanced",
                  "thread_count": 8, "allow_writing_files": False}


class SplitViolation(RuntimeError):
    pass


def code_commit() -> str:
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                              timeout=10).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True,
                               timeout=10).stdout.strip()
        return head + ("-dirty" if dirty else "")
    except Exception:
        return "unknown"


def env_hash() -> str:
    pk = {p: md.version(p) for p in ("catboost", "scikit-learn", "shap", "numpy", "pandas", "psycopg")}
    pk["python"] = sys.version.split()[0]
    return hashlib.sha256(json.dumps(pk, sort_keys=True).encode()).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def split_frame(df: pd.DataFrame, strict: bool = True):
    g = df.groupby("lot_id").agg(first=("lot_first_ts", "first"), n=("product_id", "size"),
                                 ng=("label", lambda s: int((s == "NG").sum())))
    res = split_lots([LotInfo(i, float(r["first"]), int(r["n"]), int(r["ng"])) for i, r in g.iterrows()])
    if strict and res.violations:
        raise SplitViolation("; ".join(res.violations))
    part = {k: df[df.lot_id.isin(set(v))] for k, v in res.lots.items()}
    return res, part


def prep(df: pd.DataFrame, names: list[str]) -> tuple[pd.DataFrame, list[int]]:
    X = df[names].copy()
    for c in features.CAT_FEATURES:
        X[c] = X[c].fillna("NA").astype(str)
    return X, [names.index(c) for c in features.CAT_FEATURES]


def metrics_at(y: np.ndarray, p: np.ndarray, thr: float) -> dict:
    pred = p >= thr
    tp, fp = int((pred & (y == 1)).sum()), int((pred & (y == 0)).sum())
    fn, tn = int((~pred & (y == 1)).sum()), int((~pred & (y == 0)).sum())
    return {"n": int(len(y)), "base_rate": float(y.mean()),
            "pr_auc": float(average_precision_score(y, p)) if y.any() else None,
            "recall": tp / (tp + fn) if tp + fn else None, "precision": tp / (tp + fp) if tp + fp else None,
            "confusion": {"tn": tn, "fp": fp, "fn": fn, "tp": tp}, "threshold": float(thr)}


def pick_threshold(y: np.ndarray, p: np.ndarray, target: float = TARGET_RECALL) -> float:
    """val에서 Recall 우선: Recall >= target 을 만족하는 가장 높은 임계값. 없으면 Recall 최대 쪽."""
    prec, rec, thr = precision_recall_curve(y, p)
    ok = np.nonzero(rec[:-1] >= target)[0]
    return float(thr[ok[-1]] if len(ok) else thr[0])


def shuffle_control(Xtr, ytr, Xte, yte, cat_idx, orig_pr_auc: float, runs: int = SHUFFLE_RUNS) -> dict:
    rng = np.random.default_rng(SEED)
    aucs = []
    for i in range(runs):
        m = CatBoostClassifier(**SHUFFLE_PARAMS, random_seed=SEED + i, verbose=0, cat_features=cat_idx)
        m.fit(Xtr, rng.permutation(ytr))
        aucs.append(float(average_precision_score(yte, m.predict_proba(Xte)[:, 1])))
    base = float(yte.mean())
    return {"runs": runs, "pr_auc": aucs, "mean": float(np.mean(aucs)), "max": float(np.max(aucs)),
            "base_rate": base, "mean_within_tol": abs(float(np.mean(aucs)) - base) <= SHUFFLE_BASE_TOL,
            "max_below_original": float(np.max(aucs)) < orig_pr_auc}


def train_catboost(dataset_id: str, run=None, fv: str = features.FEATURE_VERSION, shuffle_runs: int = SHUFFLE_RUNS,
                   strict_split: bool = True) -> dict:
    df = features.load_frame(dataset_id, fv, labeled=True)
    names = features.feature_names()
    res, part = split_frame(df, strict_split)
    manifest, mhash = manifest_of(res, {"dataset_id": dataset_id, "feature_version": fv})
    X = {k: prep(v, names)[0] for k, v in part.items()}
    y = {k: (v.label == "NG").astype(int).to_numpy() for k, v in part.items()}
    cat_idx = [names.index(c) for c in features.CAT_FEATURES]
    model = CatBoostClassifier(**CB_PARAMS, random_seed=SEED, verbose=0, cat_features=cat_idx)
    model.fit(X["train"], y["train"], eval_set=(X["val"], y["val"]))
    p_val, p_test = (model.predict_proba(X[k])[:, 1] for k in ("val", "test"))
    thr = pick_threshold(y["val"], p_val)
    m_val, m_test = metrics_at(y["val"], p_val, thr), metrics_at(y["test"], p_test, thr)
    sv = explain.shap_values(model, X["test"], cat_idx)
    rank = explain.ranking(sv, names)
    groups = explain.correlated_groups(rank, X["test"])
    ctrl = shuffle_control(X["train"], y["train"], X["test"], y["test"], cat_idx, m_test["pr_auc"], shuffle_runs)
    path, sha = _save(model, dataset_id, fv)
    model_id = f"cb-{dataset_id}-{fv}-{sha[:10]}"
    test_metrics = {**m_test, "shap_ranking": rank[:30], "shap_groups": groups[:15], "shuffle_control": ctrl,
                    "split_counts": res.counts, "split_ng_rates": res.ng_rates,
                    "split_violations": list(res.violations)}
    tops = [explain.shap_top(sv[i], names) for i in range(len(sv))]
    _store(run, dataset_id, fv, model_id, path, sha, names, manifest, mhash, thr, m_val, test_metrics,
           part["test"].snapshot_id.tolist(), p_test, tops, model.get_best_iteration())
    return {"model_id": model_id, "dataset_id": dataset_id, "feature_version": fv, "threshold": thr,
            "val": m_val, "test": test_metrics, "manifest_hash": mhash, "manifest": manifest, "snapshot_ids": df.snapshot_id.tolist(),
            "test_period": (part["test"].cutoff_ts.min(), part["test"].cutoff_ts.max())}


def _save(model, dataset_id: str, fv: str) -> tuple[Path, str]:
    d = Path(section("paths")["models"])
    tmp = d / f"cb-{dataset_id}-{fv}.cbm"
    model.save_model(str(tmp))
    sha = sha256_file(tmp)
    final = d / f"cb-{dataset_id}-{fv}-{sha[:10]}.cbm"
    tmp.replace(final)
    return final, sha


def _store(run, dataset_id, fv, model_id, path, sha, names, manifest, mhash, thr, m_val, test_metrics,
           snap_ids, p_test, tops, best_iter) -> None:
    inputs = [{"name": n, "dtype": "cat" if n in features.CAT_FEATURES else "float",
               "missing": "'NA' string" if n in features.CAT_FEATURES else "NaN (CatBoost native)"} for n in names]
    params = {"catboost": CB_PARAMS, "class_weights": "auto_class_weights=Balanced", "seed": SEED,
              "threshold": thr, "target_recall": TARGET_RECALL, "best_iteration": best_iter}
    sm_id = f"{dataset_id}-{fv}-{mhash[:12]}"
    with (run.fenced_tx() if run else db.tx()) as c:
        c.execute("INSERT INTO split_manifest (split_manifest_id, kind, dataset_id, manifest, manifest_sha256) "
                  "VALUES (%s, 'TABULAR', %s, %s, %s) ON CONFLICT DO NOTHING", (sm_id, dataset_id, Jsonb(manifest), mhash))
        rid = run.run_id if run else None
        c.execute("""INSERT INTO model_registry (model_id, model_type, artifact_path, artifact_sha256, input_features,
                       feature_version, params, train_dataset_id, split_manifest_id, code_commit, env_hash, job_run_id)
                     VALUES (%s, 'CATBOOST', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                  (model_id, str(path), sha, Jsonb(inputs), fv, Jsonb(params), dataset_id, sm_id, code_commit(),
                   env_hash(), rid))
        for split, m in (("val", m_val), ("test", test_metrics)):
            c.execute("INSERT INTO model_evaluation (model_id, split, metrics, threshold, job_run_id) "
                      "VALUES (%s, %s, %s, %s, %s)", (model_id, split, Jsonb(m), thr, rid))
        insert_predictions(c, model_id, snap_ids, p_test, tops, rid)


def insert_predictions(c, model_id: str, snap_ids, scores, tops, run_id) -> None:
    with c.cursor() as cur:
        cur.executemany(
            "INSERT INTO prediction (model_id, snapshot_id, job_run_id, score, shap_top) VALUES (%s,%s,%s,%s,%s) "
            "ON CONFLICT DO NOTHING",
            [(model_id, int(s), run_id, float(p), Jsonb(t)) for s, p, t in zip(snap_ids, scores, tops)])


def train_iforest(dataset_id: str, run=None, fv: str = features.FEATURE_VERSION) -> dict:
    """데이터셋 A로 학습, 임계값 = 이상 점수 상위 백분위."""
    df = features.load_frame(dataset_id, fv, labeled=False)
    names = [n for n in features.feature_names() if n not in features.CAT_FEATURES]
    med = df[names].median()
    X = df[names].fillna(med).fillna(0.0)
    m = IsolationForest(n_estimators=200, random_state=SEED, n_jobs=4).fit(X)
    score = -m.score_samples(X)
    thr = float(np.percentile(score, IF_PERCENTILE))
    d = Path(section("paths")["models"])
    tmp = d / f"if-{dataset_id}-{fv}.joblib"
    joblib.dump({"model": m, "medians": med.fillna(0.0).to_dict(), "features": names}, tmp)
    sha = sha256_file(tmp)
    path = d / f"if-{dataset_id}-{fv}-{sha[:10]}.joblib"
    tmp.replace(path)
    model_id = f"if-{dataset_id}-{fv}-{sha[:10]}"
    inputs = [{"name": n, "dtype": "float", "missing": f"median {med[n]:.6g}"} for n in names]
    pct = {f"p{q}": float(np.percentile(score, q)) for q in (50, 90, 95, 99, 100)}
    with (run.fenced_tx() if run else db.tx()) as c:
        rid = run.run_id if run else None
        c.execute("""INSERT INTO model_registry (model_id, model_type, artifact_path, artifact_sha256, input_features,
                       feature_version, params, train_dataset_id, code_commit, env_hash, job_run_id)
                     VALUES (%s, 'IFOREST', %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                  (model_id, str(path), sha, Jsonb(inputs), fv,
                   Jsonb({"n_estimators": 200, "seed": SEED, "threshold_percentile": IF_PERCENTILE,
                          "threshold": thr}), dataset_id, code_commit(), env_hash(), rid))
        c.execute("INSERT INTO model_evaluation (model_id, split, metrics, threshold, job_run_id) "
                  "VALUES (%s, 'train', %s, %s, %s)",
                  (model_id, Jsonb({"n": len(X), "score_percentiles": pct, "flag_rate": float((score >= thr).mean())}),
                   thr, rid))
    return {"model_id": model_id, "threshold": thr, "n": len(X), "score_percentiles": pct}


def latest_catboost(fv: str = features.FEATURE_VERSION) -> dict | None:
    """가장 최근에 성공한 run이 만든 CatBoost. feature_version이 같을 때만."""
    with db.tx() as c:
        return c.execute(
            """SELECT m.* FROM model_registry m JOIN job_run j ON j.run_id = m.job_run_id AND j.state = 'SUCCEEDED'
               WHERE m.model_type = 'CATBOOST' AND m.feature_version = %s ORDER BY m.created_at DESC LIMIT 1""",
            (fv,)).fetchone()


def predict_new(dataset_id: str, run, model_row: dict) -> int:
    """모델과 feature_version이 같은 Snapshot 중 예측이 없는 것에 prediction 추가."""
    fv = model_row["feature_version"]
    with db.tx() as c:
        ids = [r["snapshot_id"] for r in c.execute(
            """SELECT s.snapshot_id FROM feature_snapshot s JOIN product p USING (product_id)
               WHERE p.dataset_id = %s AND s.feature_version = %s AND NOT EXISTS
                 (SELECT 1 FROM prediction x WHERE x.snapshot_id = s.snapshot_id AND x.model_id = %s)""",
            (dataset_id, fv, model_row["model_id"]))]
    if not ids:
        return 0
    df = features.load_frame(dataset_id, fv, labeled=False)
    df = df[df.snapshot_id.isin(set(ids))]
    names = [f["name"] for f in model_row["input_features"]]
    X, cat_idx = prep(df, names)
    model = CatBoostClassifier().load_model(model_row["artifact_path"])
    p = model.predict_proba(X)[:, 1]
    sv = explain.shap_values(model, X, cat_idx)
    with run.fenced_tx() as c:
        insert_predictions(c, model_row["model_id"], df.snapshot_id.tolist(), p,
                           [explain.shap_top(sv[i], names) for i in range(len(df))], run.run_id)
    return len(df)
