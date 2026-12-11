import json

from pilot.analysis.report_validate import render_sentence, validate

TOP = ["ovn02_humidity_mean", "grade", "prs01_maint_h"]
REF = "{feature.ovn02_humidity_mean.shap}"


def raw(*sentences):
    return json.dumps({"sentences": [{"type": t, "text": x, "refs": r} for t, x, r in sentences]}, ensure_ascii=False)


def codes(v):
    return {e["code"] for e in v.errors}


def test_valid_report_passes():
    v = validate(raw(("관측", "습도 관련 Feature가 상위에 있다.", [REF]),
                     ("가설", "{feature.ovn02_humidity_mean.name} 은 불량과 관련될 수 있다.", [REF])), TOP)
    assert v.ok and len(v.sentences) == 2


def test_digits_rejected():
    assert "digit_in_text" in codes(validate(raw(("관측", "습도가 65 이상이다.", [])), TOP))
    assert "digit_in_text" in codes(validate(raw(("관측", "습도가 ６５ 이상이다.", [])), TOP))


def test_placeholder_with_digits_in_feature_name_is_not_a_digit_violation():
    v = validate(raw(("관측", "{feature.ovn02_humidity_mean.name} 가 상위이다.", [])), TOP)
    assert v.ok


def test_unknown_refs_rejected():
    assert "unknown_ref" in codes(validate(raw(("관측", "x", ["{feature.secret.shap}"])), TOP))
    assert "unknown_ref" in codes(validate(raw(("관측", "{feature.grade.bogus} 이다.", [])), TOP))
    assert "unknown_ref" in codes(validate(raw(("관측", "x", ["feature.grade.shap"])), TOP))


def test_causal_sentence_only_in_hypothesis():
    assert "causal_outside_hypothesis" in codes(validate(raw(("관측", "습도 때문에 불량이 늘었다.", [REF])), TOP))
    assert "causal_outside_hypothesis" in codes(validate(raw(("예측", "정비로 인해 불량이 늘 것이다.", [])), TOP))
    assert validate(raw(("관측", "x 상위이다.", [REF]), ("가설", "습도 때문일 수 있다.", [REF])), TOP).ok


def test_hypothesis_without_shap_ref_is_dropped_not_failed():
    v = validate(raw(("관측", "상위 Feature가 있다.", [REF]), ("가설", "공급업체 영향일 수 있다.", []),
                     ("가설", "다른 요인일 수 있다.", ["{run.ng_rate}"])), TOP)
    assert v.ok and len(v.sentences) == 1 and len(v.dropped) == 2


def test_all_dropped_means_failure():
    assert not validate(raw(("가설", "영향일 수 있다.", [])), TOP).ok


def test_schema_violations_and_bad_json():
    assert not validate("not json", TOP).ok
    assert not validate(json.dumps({"sentences": []}), TOP).ok
    assert not validate(json.dumps({"sentences": [{"type": "사실", "text": "a", "refs": []}]}), TOP).ok
    assert not validate(json.dumps({"sentences": [{"type": "관측", "text": "a"}]}), TOP).ok


def test_server_renderer_inserts_numbers():
    vals = {REF: "ovn02_humidity_mean 평균 |SHAP| 0.1234", "{feature.ovn02_humidity_mean.name}": "ovn02_humidity_mean"}
    s = {"type": "관측", "text": "{feature.ovn02_humidity_mean.name} 가 상위이다.", "refs": [REF]}
    out = render_sentence(s, vals)
    assert "0.1234" in out and out.startswith("[관측] ovn02_humidity_mean")


def test_fallback_template_used_when_llm_output_invalid():
    import pandas as pd
    from datetime import datetime, timezone
    from pilot.analysis import report
    names = ["ovn02_humidity_mean", "grade", "prs01_maint_h", "mix01_dust_fill", "shift"]
    rank = [{"feature": n, "mean_abs_shap": 1.0 - i / 10} for i, n in enumerate(names)]
    result = {"feature_version": "fv1", "model_id": "m", "snapshot_ids": [1],
              "test_period": (datetime(2026, 1, 1, tzinfo=timezone.utc),) * 2,
              "test": {"shap_ranking": rank, "base_rate": 0.1, "pr_auc": 0.5, "recall": 0.8, "precision": 0.4}}
    df = pd.DataFrame({"label": ["NG", "OK"], **{n: [1.0, 2.0] for n in names}})
    df["grade"], df["shift"] = ["A", "B"], ["A", "B"]
    ctx = report.build_context(result, df)
    bad = validate(raw(("관측", "습도가 65이다.", [])), ctx["top"])
    assert not bad.ok
    tpl = report.template_sentences(ctx)
    assert validate(json.dumps({"sentences": tpl}, ensure_ascii=False), ctx["top"]).ok


def _ctx():
    import pandas as pd
    from datetime import datetime, timezone
    from pilot.analysis import report
    names = ["ovn02_humidity_mean", "grade", "prs01_maint_h", "mix01_dust_fill", "shift"]
    rank = [{"feature": n, "mean_abs_shap": 1.0 - i / 10} for i, n in enumerate(names)]
    result = {"feature_version": "fv1", "model_id": "m", "snapshot_ids": [1],
              "test_period": (datetime(2026, 1, 1, tzinfo=timezone.utc),) * 2,
              "test": {"shap_ranking": rank, "base_rate": 0.1, "pr_auc": 0.5, "recall": 0.8, "precision": 0.4}}
    df = pd.DataFrame({"label": ["NG", "OK"], **{n: [1.0, 2.0] for n in names}})
    df["grade"], df["shift"] = ["A", "B"], ["A", "B"]
    return report.build_context(result, df)


def test_llm_retry_recovers_then_fallback_keeps_raw():
    from pilot.analysis import report
    ctx = _ctx()
    good = raw(("관측", "{feature.grade.name} 가 상위이다.", [REF.replace("ovn02_humidity_mean", "grade")]))
    calls = iter(["EQ-OVN-02는 2번", good])
    r, v, hist = report.run_llm(ctx, lambda s, u: next(calls))
    assert v.ok and r == good and any(h["code"] == "previous_raw" for h in hist)
    r, v, hist = report.run_llm(ctx, lambda s, u: "숫자 12")
    assert not v.ok and r == "숫자 12" and hist           # 원본 응답과 오류가 남는다
    def boom(s, u): raise ConnectionError("down")
    r, v, hist = report.run_llm(ctx, boom)
    assert not v.ok and r is None and hist[0]["code"] == "llm_call"


# --- 1차 사람 검토 결함 (docs/acceptance/llm_reports_for_review.md A~D) ---
DIR = "{feature.ovn02_humidity_mean.direction}"


def test_direction_words_outside_placeholder_rejected():
    for text in ("경화로 B 습도 평균이 NG 대비 높은 값을 보일 수 있다.",          # A
                 "자재 등급이 NG 쪽 값에서 OK 대비 범주로 나타난다.",              # B
                 "경화로 B 습도 평균이 NG 쪽 값으로 나타나는 경우가 많다."):      # C
        assert "direction_word" in codes(validate(raw(("가설", text, [REF])), TOP)), text


def test_direction_via_placeholder_passes():
    v = validate(raw(("관측", "{feature.ovn02_humidity_mean.name}: " + DIR + ".", [REF]),
                     ("가설", "{feature.ovn02_humidity_mean.name} 의 차이는 불량과 관련될 가능성이 있다.", [REF])), TOP)
    assert "direction_word" in codes(v)                       # '차이'도 방향 표현
    v = validate(raw(("관측", "{feature.ovn02_humidity_mean.name}: " + DIR + ".", [REF]),
                     ("가설", "{feature.ovn02_humidity_mean.name} 은 불량과 관련될 가능성이 있다.", [REF])), TOP)
    assert v.ok, v.errors


def test_two_features_in_one_sentence_rejected():                                  # D
    two = ("가설", "{feature.grade.name} 에 따라 {feature.ovn02_humidity_mean.name} 이 달라질 수 있다.",
           [REF, "{feature.grade.shap}"])
    assert "multi_feature" in codes(validate(raw(two), TOP))
    alias = ("가설", "자재 등급에 따라 {feature.ovn02_humidity_mean.name} 이 달라질 수 있다.", [REF])
    assert "multi_feature" in codes(validate(raw(alias), TOP, aliases={"grade": "자재 등급"}))


def test_categorical_direction_reports_same_or_different():
    import pandas as pd
    from pilot.analysis import report
    same = pd.DataFrame({"label": ["NG", "OK"], "grade": ["A", "A"]})
    diff = pd.DataFrame({"label": ["NG", "OK"], "grade": ["C", "A"]})
    assert report.feature_stats(same, "grade")[2] == "같음"
    assert report.feature_stats(diff, "grade")[2] == "다름"
    ctx = _ctx()
    assert ctx["values"]["{feature.grade.direction}"].startswith("NG·OK 최빈값이 다름")
    assert "NG 쪽 평균" in ctx["values"]["{feature.ovn02_humidity_mean.direction}"]


def test_hypothesis_on_feature_without_difference_rejected():
    hyp = ("가설", "{feature.grade.name}의 비교 결과({feature.grade.direction})는 불량과 관련될 가능성이 있다.",
           ["{feature.grade.shap}"])
    assert "hypothesis_no_difference" in codes(validate(raw(hyp), TOP, no_difference={"grade"}))
    obs = ("관측", "{feature.grade.name}: {feature.grade.direction}.", ["{feature.grade.shap}"])
    assert validate(raw(obs), TOP, no_difference={"grade"}).ok      # 관측으로는 쓸 수 있다
    assert _ctx()["no_difference"] == set()                          # _ctx 데이터는 모두 차이 있음
