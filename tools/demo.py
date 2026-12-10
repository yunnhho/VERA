"""12장 기능: A/B 시연 시나리오 3회 연속 성공 판정 (docs/시연_시나리오.md 의 단계를 자동 확인).

P5 화면 스크립트를 streamlit AppTest로 실행해 각 단계에서 예외가 없고 기대 내용이 보이는지 본다.
실시간 단계는 가동 중인 시스템(감독자)이 필요하다.
usage: python -m tools.demo --runs 3 [--a A_s1] [--b B_s1]
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from streamlit.testing.v1 import AppTest

from pilot import db
from pilot.config import ROOT

APP = str(ROOT / "pilot" / "ui" / "p5.py")
OUT = ROOT / "var" / "acceptance" / "demo"
LIVE_WAIT_S = 120


def page(name: str, **select) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.sidebar.radio[0].set_value(name).run()
    for key, value in select.items():
        box = next(s for s in at.selectbox if s.label == key or s.key == key)
        box.set_value(value).run()
    if at.exception:
        raise AssertionError(f"{name}: {at.exception[0].message}")
    return at


def text(at: AppTest) -> str:
    parts = [e.value for kind in ("markdown", "info", "warning", "error", "subheader", "header", "caption")
             for e in getattr(at, kind)]
    return "\n".join(str(p) for p in parts)


def latest_live_done() -> int | None:
    with db.tx() as c:
        r = c.execute("""SELECT i.inspection_id FROM inspection i JOIN inspection_job j ON j.job_id = i.job_id
                         WHERE i.dataset_id = 'LIVE' AND i.method = 'AI' AND i.decided_at > now() - interval '1 min'
                         ORDER BY i.inspection_id DESC LIMIT 1""").fetchone()
    return r["inspection_id"] if r else None


def step(name: str, fn) -> dict:
    t0 = time.time()
    try:
        detail = fn()
        return {"step": name, "ok": True, "sec": round(time.time() - t0, 1), "detail": detail}
    except Exception as e:   # 시연 판정: 어떤 단계 실패도 기록하고 그 회차를 실패로 본다
        return {"step": name, "ok": False, "sec": round(time.time() - t0, 1), "detail": f"{type(e).__name__}: {e}"}


def demo_a(ds_a: str) -> list[dict]:
    def live():
        t0 = time.time()
        while (iid := latest_live_done()) is None:
            if time.time() - t0 > LIVE_WAIT_S:
                raise AssertionError(f"{LIVE_WAIT_S}s 안에 새 LIVE 판정 없음")
            time.sleep(5)
        at = page("실시간 검사", live_ds="LIVE")
        assert at.selectbox[1].options, "검사 목록 비어 있음"
        return {"inspection_id": iid}

    def spc():
        at = page("환경·SPC", spc_ds=ds_a)
        assert "Alert" in text(at), "Alert 영역 없음"
        return {"charts": len(at.get("line_chart")) + len(at.get("vega_lite_chart"))}

    def baseline():
        at = page("원인 분석", dataset=ds_a)
        assert any("IFOREST" in str(o) for o in at.selectbox[1].options), "A 기준선 IForest 모델 없음"
        return {"models": len(at.selectbox[1].options)}
    return [step("A1 실시간 판정", live), step("A2 환경·SPC", spc), step("A3 평상시 기준선(IForest)", baseline)]


def demo_b(ds_b: str) -> list[dict]:
    def analysis():
        at = page("원인 분석", dataset=ds_b)
        t = text(at)
        assert "기능 검증" in t and "SHAP" in t, "고지 또는 SHAP 영역 없음"
        assert "예측 결과가 없습니다" not in t and "해당 정보 없음" not in t, "예측 또는 SHAP 막대 없음"
        assert any("CATBOOST" in str(o) for o in at.selectbox[1].options), "CatBoost 모델 없음"
        return {"tables": len(at.dataframe)}

    def rep():
        at = page("리포트")
        body = text(at)
        assert "검증되지 않은 가설" in body and "원인 후보" in body, "리포트 고지·원인 후보 없음"
        return {"fallback_shown": "템플릿 대체본" in body}
    return [step("B1 원인 분석(SHAP)", analysis), step("B2 LLM 리포트", rep)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--a", default="A_s1")
    ap.add_argument("--b", default="B_s1")
    a = ap.parse_args()
    runs = []
    for i in range(1, a.runs + 1):
        steps = demo_a(a.a) + demo_b(a.b)
        runs.append({"run": i, "ok_a": all(s["ok"] for s in steps if s["step"][0] == "A"),
                     "ok_b": all(s["ok"] for s in steps if s["step"][0] == "B"), "steps": steps})
    res = {"runs": runs, "pass_a_3_consecutive": all(r["ok_a"] for r in runs),
           "pass_b_3_consecutive": all(r["ok_b"] for r in runs)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    return 0 if res["pass_a_3_consecutive"] and res["pass_b_3_consecutive"] else 1


if __name__ == "__main__":
    sys.exit(main())
