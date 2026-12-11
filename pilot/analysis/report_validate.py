"""LLM 리포트 출력 검증과 서버 측 렌더링 (설계서 4.3 6번, v1.4 근거 규칙). 순수 로직.

LLM은 JSON {"sentences": [{"type","text","refs"}]} 만 낸다. 숫자·단위·기간은 서버가 placeholder 자리에 넣는다.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

KINDS = ("관측", "예측", "가설")
SCHEMA = {
    "type": "object",
    "properties": {"sentences": {"type": "array", "minItems": 1, "maxItems": 8, "items": {
        "type": "object",
        "properties": {"type": {"type": "string", "enum": list(KINDS)},
                       "text": {"type": "string", "maxLength": 240},
                       "refs": {"type": "array", "items": {"type": "string"}, "maxItems": 6}},
        "required": ["type", "text", "refs"]}}},
    "required": ["sentences"],
}
PLACEHOLDER = re.compile(r"\{[^{}]*\}")
DIGIT = re.compile(r"\d")                      # 유니코드 숫자 전부 (전각 포함)
CAUSAL = re.compile(r"때문|인해|인한|원인|초래|유발|야기|탓|이유로|결과로|영향으로|일으키")
# NG/OK 비교·방향은 서버가 렌더하는 {feature.X.direction} 으로만 쓴다 (1차 사람 검토 결함 A·B·C)
DIRECTION = re.compile(r"NG|OK|대비|보다|높|낮|비슷|범주|많|적은|적게|증가|감소|크게|차이|다르|달라")
FEATURE_REF = re.compile(r"^\{feature\.([A-Za-z0-9_]+)\.(name|shap|mean_ng|mean_ok|unit|direction)\}$")
FEATURE_KINDS = ("name", "shap", "mean_ng", "mean_ok", "unit", "direction")
GLOBAL_REFS = ("{run.ng_rate}", "{run.period}", "{model.pr_auc}", "{model.recall}", "{model.precision}")


def allowed_refs(top_features: list[str]) -> set[str]:
    return set(GLOBAL_REFS) | {f"{{feature.{f}.{k}}}" for f in top_features for k in FEATURE_KINDS}


def _feature_of(ref: str) -> str | None:
    m = FEATURE_REF.match(ref)
    return m.group(1) if m else None


@dataclass
class Validation:
    ok: bool
    sentences: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)     # 전체 실패 사유
    dropped: list[dict] = field(default_factory=list)    # 근거 없는 가설로 제거된 문장


def validate(raw: str, top_features: list[str], aliases: dict[str, str] | None = None,
             no_difference: set[str] | None = None) -> Validation:
    """top_features: SHAP Top N Feature 이름. aliases: Feature -> 한글 별칭 (본문 언급 탐지용).
    no_difference: NG/OK 차이가 없는(같음·비슷) Feature, 가설 대상에서 제외.
    오류가 하나라도 있으면 ok=False (템플릿으로 대체)."""
    errs: list[dict] = []
    try:
        obj = json.loads(raw)
    except (TypeError, ValueError) as e:
        return Validation(False, errors=[{"code": "json", "detail": str(e)[:200]}])
    items = obj.get("sentences") if isinstance(obj, dict) else None
    if not isinstance(items, list) or not 1 <= len(items) <= 8:
        return Validation(False, errors=[{"code": "schema", "detail": "sentences 배열 1~8개 필요"}])
    allow, top = allowed_refs(top_features), set(top_features)
    kept, dropped = [], []
    for i, s in enumerate(items):
        e = _check_sentence(i, s, allow, top, aliases or {}, no_difference or set())
        if e:
            errs += e
        elif _grounded(s, top) or s["type"] != "가설":
            kept.append(s)
        else:
            dropped.append({"index": i, "code": "hypothesis_without_shap_ref", "text": s["text"]})
    if not errs and not kept:
        errs.append({"code": "no_sentences", "detail": "검증 통과 문장 없음"})
    return Validation(not errs, kept if not errs else [], errs, dropped)


def _check_sentence(i: int, s, allow: set[str], top: set[str], aliases: dict[str, str],
                    no_difference: set[str]) -> list[dict]:
    if not (isinstance(s, dict) and isinstance(s.get("type"), str) and isinstance(s.get("text"), str)
            and isinstance(s.get("refs"), list) and all(isinstance(r, str) for r in s["refs"])):
        return [{"index": i, "code": "schema", "detail": "type/text/refs 형식 위반"}]
    out = []
    if s["type"] not in KINDS:
        out.append({"index": i, "code": "bad_type", "detail": s["type"]})
    holders = PLACEHOLDER.findall(s["text"])
    for r in [*holders, *s["refs"]]:
        if r not in allow:
            out.append({"index": i, "code": "unknown_ref", "detail": r})
    if DIGIT.search(PLACEHOLDER.sub("", s["text"])):
        out.append({"index": i, "code": "digit_in_text", "detail": s["text"][:80]})
    bare = PLACEHOLDER.sub("", s["text"])
    if CAUSAL.search(bare) and s["type"] != "가설":
        out.append({"index": i, "code": "causal_outside_hypothesis", "detail": s["text"][:80]})
    if m := DIRECTION.search(bare):
        out.append({"index": i, "code": "direction_word", "detail": f"{m.group(0)}: {s['text'][:80]}"})
    feats = {f for r in [*holders, *s["refs"]] if (f := _feature_of(r))} | {f for f, a in aliases.items() if a in bare}
    if len(feats) > 1:                          # Feature 간 관계를 지어내지 못하게 한 문장에 하나 (결함 D)
        out.append({"index": i, "code": "multi_feature", "detail": ", ".join(sorted(feats))})
    if s["type"] == "가설" and feats & no_difference:   # 차이 없는 Feature로 불량 관련 가설을 세우지 않는다
        out.append({"index": i, "code": "hypothesis_no_difference", "detail": ", ".join(sorted(feats & no_difference))})
    return out


def _grounded(s: dict, top: set[str]) -> bool:
    refs = [*PLACEHOLDER.findall(s["text"]), *s["refs"]]
    return any(_feature_of(r) in top for r in refs if _feature_of(r))


def render_sentence(s: dict, values: dict[str, str]) -> str:
    """placeholder를 값으로 치환하고, refs 근거를 뒤에 붙인다. 숫자·단위는 여기서만 들어간다."""
    text = PLACEHOLDER.sub(lambda m: values.get(m.group(0), ""), s["text"])
    ev = [values[r] for r in s["refs"] if r in values and _feature_of(r) is not None and r.endswith(".shap}")]
    return f"[{s['type']}] {text}" + (f" (근거: {', '.join(ev)})" if ev else "")
