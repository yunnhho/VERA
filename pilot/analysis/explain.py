"""SHAP 계산, 평균 |SHAP| 순위, 상관 Feature 묶음 (설계서 4.3 v1.4 / v1.5)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import shap
from catboost import CatBoostClassifier, Pool

CORR_GROUP = 0.8
TOP_N = 5


def shap_values(model: CatBoostClassifier, X: pd.DataFrame, cat_idx: list[int]) -> np.ndarray:
    """TreeExplainer로 (n, features) SHAP 값. 이진 분류의 양성 class 기준."""
    sv = shap.TreeExplainer(model).shap_values(Pool(X, cat_features=cat_idx))
    if isinstance(sv, list):
        sv = sv[-1]
    sv = np.asarray(sv)
    return sv[..., 0] if sv.ndim == 3 else sv[:, :X.shape[1]]


def ranking(sv: np.ndarray, names: list[str]) -> list[dict]:
    m = np.abs(sv).mean(axis=0)
    return [{"feature": names[i], "mean_abs_shap": float(m[i])} for i in np.argsort(-m)]


def correlated_groups(rank: list[dict], X: pd.DataFrame, threshold: float = CORR_GROUP) -> list[dict]:
    """평균 |SHAP| 큰 순으로 Feature를 하나씩 대표로 잡고, 대표와 |r| > threshold 인 미배정 Feature를 묶는다.
    묶음 점수 = 구성원 평균 |SHAP| 합. 범주형은 상관을 구하지 않고 단독 묶음이다."""
    num = X.select_dtypes("number")
    corr = num.corr(min_periods=30).abs()
    score = {r["feature"]: r["mean_abs_shap"] for r in rank}
    left, groups = [r["feature"] for r in rank], []
    while left:
        head = left.pop(0)
        mem = [f for f in left if head in corr.index and f in corr.columns and corr.loc[head, f] > threshold]
        left = [f for f in left if f not in mem]
        members = [head] + mem
        groups.append({"head": head, "members": members, "score": float(sum(score[f] for f in members))})
    return sorted(groups, key=lambda g: -g["score"])


def shap_top(sv_row: np.ndarray, names: list[str], n: int = TOP_N) -> list[dict]:
    idx = np.argsort(-np.abs(sv_row))[:n]
    return [{"feature": names[i], "shap": float(sv_row[i])} for i in idx]
