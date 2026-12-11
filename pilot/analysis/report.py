"""LLM 리포트 (Phase 5): 고정 템플릿 입력 -> Ollama structured output -> 검증 -> 서버 렌더 -> report 저장."""
from __future__ import annotations

import hashlib
import json
import logging

import pandas as pd
import requests
from psycopg.types.json import Jsonb

from pilot import db, rules
from pilot.analysis import features
from pilot.analysis.report_validate import SCHEMA, Validation, render_sentence, validate
from pilot.analysis.split import canonical
from pilot.config import section
from pilot.proc import utcnow

log = logging.getLogger(__name__)
PROMPT_VERSION = "report-v2"   # v2: 방향 placeholder, 한 문장 한 Feature (1차 사람 검토 결함)
TOP_N = 5
MAX_ATTEMPTS = 2
B_NOTICE = ("같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증. "
            "시연 B는 분석 파이프라인이 미리 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 불량 원인 "
            "분석 성능을 뜻하지 않는다.")
SYSTEM = ("당신은 제조 데이터 분석 보조자다. 반드시 지정된 JSON 형식으로만 답한다. 규칙: "
          "1) 문장 유형은 관측, 예측, 가설 중 하나. 2) 아라비아 숫자(0-9)를 절대 쓰지 않는다. 수치, 단위, 기간, "
          "Feature 이름은 모두 입력에 주어진 {placeholder} 그대로 text 안에 넣거나 refs에 넣는다. "
          "설비 코드(EQ-...)나 숫자가 든 이름을 직접 쓰지 말고 반드시 {feature.<이름>.name} 으로 쓴다. "
          "3) 원인·이유를 말하는 문장은 유형을 가설로 하고, 단정하지 말고 가능성으로 쓴다. 관측과 예측 문장에는 "
          "원인 표현(때문, 인해, 원인 등)을 쓰지 않는다. 4) 가설 문장의 refs에는 SHAP 상위 Feature의 "
          "{feature.<이름>.shap} 참조를 하나 이상 넣는다. 5) 문장은 4~6개, 한 문장은 짧게. "
          "6) NG와 OK 비교(높다, 낮다, 비슷하다, 같다, 다르다, 차이, 대비, 많다 등)는 직접 쓰지 말고 "
          "반드시 {feature.<이름>.direction} placeholder로만 쓴다. NG, OK라는 글자도 직접 쓰지 않는다. "
          "7) 한 문장에는 Feature를 하나만 쓴다. Feature끼리의 관계(어떤 Feature가 다른 Feature에 따라 달라진다 등)는 "
          "입력에 없으므로 쓰지 않는다. 8) 가설 대상이 아니오인 Feature로는 가설 문장을 쓰지 않는다.")


def metric_of(feature: str) -> str | None:
    return next((m for m in features.UNITS if f"_{m}_" in feature), None)


def feature_stats(df: pd.DataFrame, name: str) -> tuple[str, str, str]:
    """(NG 쪽 값, OK 쪽 값, 방향: 높음/낮음/비슷, 범주형은 최빈값과 같음/다름)."""
    ng, ok = df[df.label == "NG"][name], df[df.label != "NG"][name]
    if name in features.CAT_FEATURES:
        a, b = str(ng.mode().iat[0]), str(ok.mode().iat[0])
        return a, b, "같음" if a == b else "다름"
    a, b = ng.mean(), ok.mean()
    d = "비슷" if pd.isna(a) or pd.isna(b) or abs(a - b) <= 0.05 * max(abs(b), 1e-9) else ("높음" if a > b else "낮음")
    return f"{a:.3f}", f"{b:.3f}", d


def direction_text(ng: str, ok: str, direction: str, unit: str) -> str:
    """서버가 렌더하는 NG/OK 비교 문구. LLM은 {feature.X.direction} 자리만 쓴다."""
    if direction == "같음":
        return f"NG·OK 최빈값이 같음({ng})"
    if direction == "다름":
        return f"NG·OK 최빈값이 다름(NG {ng}, OK {ok})"
    a, b = f"{ng} {unit}".strip(), f"{ok} {unit}".strip()
    if direction == "비슷":
        return f"NG 쪽 평균({a})과 OK 쪽 평균({b})이 비슷함"
    return f"NG 쪽 평균({a})이 OK 쪽 평균({b})보다 {'높음' if direction == '높음' else '낮음'}"


def unit_of(name: str) -> str:
    if name.endswith("_fill"):
        return "비율"
    if name.endswith("_maint_h"):
        return "시간"
    if name.endswith("_alert_n"):
        return "건"
    if name.endswith("_alert_s"):
        return "초"
    return features.UNITS.get(metric_of(name) or "", "")


def build_context(result: dict, df_test: pd.DataFrame) -> dict:
    """LLM 입력 + 서버 렌더용 값 사전. 숫자는 values에만 있고 LLM에는 방향·순위만 준다."""
    dic = {f.name: f for f in features.dictionary()}
    rank = result["test"]["shap_ranking"][:TOP_N]
    top = [r["feature"] for r in rank]
    values = {"{run.ng_rate}": f"{result['test']['base_rate']:.3f}",
              "{run.period}": f"{result['test_period'][0]:%Y-%m-%d %H:%M} ~ {result['test_period'][1]:%Y-%m-%d %H:%M} UTC",
              "{model.pr_auc}": f"{result['test']['pr_auc']:.3f}",
              "{model.recall}": f"{result['test']['recall']:.3f}",
              "{model.precision}": f"{result['test']['precision']:.3f}"}
    items = []
    for i, r in enumerate(rank, 1):
        n = r["feature"]
        ng, ok, direction = feature_stats(df_test, n)
        u = unit_of(n)
        values.update({f"{{feature.{n}.name}}": n, f"{{feature.{n}.shap}}": f"{n} 평균 |SHAP| {r['mean_abs_shap']:.4f}",
                       f"{{feature.{n}.mean_ng}}": f"{ng} {u}".strip(), f"{{feature.{n}.mean_ok}}": f"{ok} {u}".strip(),
                       f"{{feature.{n}.unit}}": u, f"{{feature.{n}.direction}}": direction_text(ng, ok, direction, u)})
        spec = rules.spec_limits().get(metric_of(n) or "")
        items.append({"rank": i, "feature": n, "description": dic[n].description, "source": dic[n].source,
                      "ng_vs_ok": direction, "spec": "있음 (서버 표시)" if spec else "없음"})
    return {"top": top, "values": values, "items": items, "aliases": {n: prompt_desc(n) for n in top},
            "no_difference": {it["feature"] for it in items if it["ng_vs_ok"] in ("같음", "비슷")},
            "input": {"feature_version": result["feature_version"], "top_features": items,
                      "allowed_refs": sorted(values), "model_id": result["model_id"]}}


EQ_ALIAS = {"mix01": "원료 혼합기", "prs01": "성형 프레스", "ovn01": "경화로 A", "ovn02": "경화로 B",
            "ctg01": "표면 코팅기", "ins01": "검사 스테이션"}
METRIC_KR = {"temperature": "온도", "humidity": "습도", "dust": "분진", "vibration": "진동", "mix_speed": "혼합 속도",
             "press_pressure": "성형 압력", "oven_temp": "경화 온도", "coating_speed": "코팅 속도"}
SUFFIX_KR = {"mean": "평균", "max": "최댓값", "std": "표준편차", "dev": "설정 대비 편차", "fill": "표본 충족률",
             "maint_h": "마지막 정비 후 경과 시간", "alert_n": "방문 중 Alert 건수", "alert_s": "방문 중 Alert 지속 시간"}


def prompt_desc(name: str) -> str:
    """LLM이 숫자가 든 설비 코드를 따라 쓰지 않도록 한글 별칭 설명을 준다."""
    if name in features.CAT_FEATURES:
        return {"supplier_id": "공급업체", "grade": "자재 등급", "shift": "교대조", "step3_equipment": "경화 공정 설비"}[name]
    eq, rest = name.split("_", 1)
    metric = next((m for m in METRIC_KR if rest.startswith(m + "_")), None)
    suffix = rest[len(metric) + 1:] if metric else rest
    return f"{EQ_ALIAS[eq]} {METRIC_KR.get(metric, '')} {SUFFIX_KR[suffix]}".replace("  ", " ")


def user_prompt(ctx: dict) -> str:
    lines = ["[입력] SHAP 상위 Feature (원인 후보, 검증되지 않음)"]
    for it in ctx["items"]:
        f = it["feature"]   # 방향 단어는 주지 않는다: LLM이 그대로 베껴 쓴다 (v2 시험)
        lines.append(f"- 순위 {it['rank']}: {{feature.{f}.name}} | 설명: {prompt_desc(f)} | "
                     f"NG/OK 비교 문구: {{feature.{f}.direction}} | 근거: {{feature.{f}.shap}} | "
                     f"가설 대상: {'아니오 (관측으로만)' if f in ctx['no_difference'] else '예'}")
    f = next((n for n in ctx["top"] if n not in ctx["no_difference"]), ctx["top"][0])
    lines += ["", "[전체 참조] {run.ng_rate} {run.period} {model.pr_auc} {model.recall} {model.precision}",
              "[문장 예시] " + json.dumps({"type": "관측", "text": f"{{feature.{f}.name}}: {{feature.{f}.direction}}.",
                                       "refs": [f"{{feature.{f}.shap}}"]}, ensure_ascii=False),
              "[문장 예시] " + json.dumps({"type": "가설", "text": f"{{feature.{f}.name}}의 비교 결과({{feature.{f}.direction}})는 불량과 관련될 가능성이 있다.",
                                       "refs": [f"{{feature.{f}.shap}}"]}, ensure_ascii=False),
              "위 규칙대로 JSON만 출력하라. 숫자, NG, OK, 비교 단어는 쓰지 말고 placeholder를 쓴다. 한 문장에 Feature 하나."]
    return "\n".join(lines)


def llm_quant() -> str:
    cfg = section("llm")
    try:
        r = requests.post(f"{cfg['host']}/api/show", json={"model": cfg["model"]}, timeout=30).json()
        return f"{cfg['model']}-{r['details']['quantization_level']}"
    except Exception:
        log.exception("quantization 조회 실패")
        return f"{cfg['model']}-unknown"


def ollama_chat(system: str, user: str) -> str:
    cfg = section("llm")
    r = requests.post(f"{cfg['host']}/api/chat", timeout=cfg["timeout_s"], json={
        "model": cfg["model"], "stream": False, "format": SCHEMA, "think": False, "keep_alive": 0,
        "options": {"num_thread": cfg["num_thread"], "temperature": 0, "seed": 1, "num_predict": 800},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
    r.raise_for_status()
    return r.json()["message"]["content"]


def template_sentences(ctx: dict) -> list[dict]:
    top = ctx["top"]
    out = [{"type": "관측", "text": f"{{feature.{n}.name}}: {{feature.{n}.direction}}.", "refs": [f"{{feature.{n}.shap}}"]}
           for n in top[:3]]
    out.append({"type": "가설", "text": "위 Feature는 불량 예측에 기여한 요인이며, 실제 원인인지는 검증되지 않았다.",
                "refs": [f"{{feature.{top[0]}.shap}}"]})
    return out


def render_body(header: dict, result: dict, ctx: dict, sentences: list[dict], fallback: bool) -> str:
    t, v = result["test"], ctx["values"]
    L = ["# 분석 리포트", "", f"- 데이터셋: {header['dataset_id']} ({header['kind']})",
         f"- 분석 기간: {v['{run.period}']}", f"- 모델: {result['model_id']} (feature_version {result['feature_version']})",
         f"- 실행 시각: {header['run_at']:%Y-%m-%d %H:%M:%S} UTC", "- **검증되지 않은 가설**: 아래 원인 후보는 예측 기여 요인이며 인과를 뜻하지 않는다."]
    if header["kind"] in ("B", "B_SHUFFLE"):
        L.append(f"- 고지: {B_NOTICE}")
    if fallback:
        L.append("- 이 리포트는 LLM 출력 검증 실패로 템플릿으로 대체되었다.")
    c = t["confusion"]
    L += ["", "## 모델 성능 (test, 한 번만 평가)", "", "| PR-AUC | Recall | Precision | 임계값 | TP | FP | FN | TN | 기저 불량률 |",
          "|---|---|---|---|---|---|---|---|---|",
          f"| {t['pr_auc']:.3f} | {t['recall']:.3f} | {t['precision']:.3f} | {t['threshold']:.3f} | {c['tp']} | {c['fp']} | {c['fn']} | {c['tn']} | {t['base_rate']:.3f} |",
          "", "## 원인 후보 (평균 |SHAP| Top)", "", "| 순위 | Feature | 평균 abs(SHAP) |", "|---|---|---|"]
    L += [f"| {i} | {r['feature']} | {r['mean_abs_shap']:.4f} |" for i, r in enumerate(t["shap_ranking"][:TOP_N], 1)]
    L += ["", "상관 묶음 (|r|>0.8 함께 보고):", ""]
    L += [f"- {', '.join(g['members'][:6])} (합 {g['score']:.4f})" for g in t["shap_groups"][:5]]
    warn = [r["feature"] for r in t["shap_ranking"][:TOP_N] if r["feature"].endswith("_fill")]
    if warn:
        L += ["", f"경고: 표본 충족률 Feature가 상위에 있다 (결측 편향 가능): {', '.join(warn)}"]
    L += ["", "## 요약", ""] + [f"- {render_sentence(s, v)}" for s in sentences]
    return "\n".join(L)


def run_llm(ctx: dict, chat=ollama_chat) -> tuple[str | None, Validation, list[dict]]:
    """검증 실패 시 오류 코드를 알려 주고 한 번 더. 반환: (마지막 원본 응답, 검증 결과, 전체 오류 이력)."""
    user = user_prompt(ctx)
    history: list[dict] = []
    raw, val = None, Validation(False)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        codes = sorted({e["code"] for e in val.errors})
        try:
            raw = chat(SYSTEM, user if attempt == 1 else f"{user}\n[이전 출력 오류] {', '.join(codes)} 를 고쳐서 다시 출력하라.")
            val = validate(raw, ctx["top"], ctx["aliases"], ctx["no_difference"])
        except Exception as e:                   # Ollama 불가 -> 템플릿
            log.exception("LLM 호출 실패")
            val = Validation(False, errors=[{"code": "llm_call", "detail": f"{type(e).__name__}: {e}"[:300]}])
        history += [{**x, "attempt": attempt} for x in val.errors]
        if val.ok:
            break
        if attempt < MAX_ATTEMPTS and raw is not None:
            history.append({"code": "previous_raw", "attempt": attempt, "raw": raw})
    return raw, val, history


def generate_report(dataset_id: str, result: dict, df_test: pd.DataFrame, run, chat=ollama_chat) -> dict:
    ctx = build_context(result, df_test)
    raw, val, errors = run_llm(ctx, chat)
    fallback = not val.ok
    sentences = val.sentences if val.ok else template_sentences(ctx)
    with db.tx() as c:
        kind = c.execute("SELECT kind FROM dataset WHERE dataset_id = %s", (dataset_id,)).fetchone()["kind"]
    header = {"dataset_id": dataset_id, "kind": kind, "run_at": utcnow()}
    body = render_body(header, result, ctx, sentences, fallback)
    input_hash = hashlib.sha256(canonical({"snapshots": sorted(result["snapshot_ids"]), "input": ctx["input"],
                                           "prompt_version": PROMPT_VERSION}).encode()).hexdigest()
    p0, p1 = result["test_period"]
    with run.fenced_tx() as c:
        rid = c.execute(
            """INSERT INTO report (job_run_id, dataset_id, period_start, period_end, model_id, input_hash,
                  prompt_version, llm_model, raw_response, validation_errors, fallback_used, body)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING report_id""",
            (run.run_id, dataset_id, p0, p1, result["model_id"], input_hash, PROMPT_VERSION, llm_quant(), raw,
             Jsonb(errors + [{"code": "dropped", **d} for d in val.dropped]), fallback, body)).fetchone()["report_id"]
    return {"report_id": rid, "fallback_used": fallback, "errors": errors, "dropped": val.dropped, "body": body,
            "raw": raw}
