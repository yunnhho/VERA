"""P5 Streamlit 화면: 실시간 검사 / 환경·SPC / 원인 분석 / 리포트 / 운영.

실행: streamlit run pilot/ui/p5.py --server.address 127.0.0.1  (읽기는 DB 직접, 쓰기는 P4 API)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from pilot.rules import control_limits, limits_for  # noqa: E402
from pilot.ui.common import (api_post, draw_boxes, load_image, normalize_shap, query,  # noqa: E402
                             start_heartbeat)

st.set_page_config(page_title="비전 AI + 환경 판정 파일럿", layout="wide")
start_heartbeat()

COUNTS_SQL = """
WITH s AS (
  SELECT f.result AS final,
         (SELECT i.result FROM inspection i WHERE i.product_id = p.product_id AND i.method = 'AI'
          ORDER BY i.inspection_id DESC LIMIT 1) AS ai,
         (SELECT j.state FROM inspection_job j WHERE j.product_id = p.product_id AND j.dataset_id = p.dataset_id
          ORDER BY j.job_id DESC LIMIT 1) AS js
  FROM product p LEFT JOIN inspection f ON f.product_id = p.product_id AND f.is_final
  WHERE p.dataset_id = %s)
SELECT count(*) FILTER (WHERE final = 'OK') AS ok,
       count(*) FILTER (WHERE final = 'NG') AS ng,
       count(*) FILTER (WHERE final IS NULL AND ai = 'REVIEW') AS review,
       count(*) FILTER (WHERE final IS NULL AND ai IS DISTINCT FROM 'REVIEW'
                        AND js IN ('MISSED', 'FAILED_FINAL')) AS unjudged,
       count(*) FILTER (WHERE final IS NULL AND ai IS NULL AND COALESCE(js, '') NOT IN ('MISSED', 'FAILED_FINAL'))
         AS in_flight
FROM s"""

LATEST_SQL = """
SELECT p.product_id, COALESCE(f.result, '미판정') AS 최종판정, f.method AS 판정방식,
       a.inspection_id AS ai_inspection_id, a.result AS ai_result, a.inferred_at,
       (SELECT j.state FROM inspection_job j WHERE j.product_id = p.product_id AND j.dataset_id = p.dataset_id
        ORDER BY j.job_id DESC LIMIT 1) AS job_state
FROM product p
LEFT JOIN inspection f ON f.product_id = p.product_id AND f.is_final
LEFT JOIN LATERAL (SELECT * FROM inspection i WHERE i.product_id = p.product_id AND i.method = 'AI'
                   ORDER BY i.inspection_id DESC LIMIT 1) a ON true
WHERE p.dataset_id = %s ORDER BY p.created_at DESC LIMIT 30"""


def datasets(kinds: tuple[str, ...] | None = None) -> list[str]:
    rows = query("SELECT dataset_id FROM dataset WHERE %s::text[] IS NULL OR kind = ANY(%s) ORDER BY dataset_id",
                 (list(kinds) if kinds else None, list(kinds) if kinds else None))
    return [r["dataset_id"] for r in rows]


# ---------- 1. 실시간 검사 ----------
@st.fragment(run_every="5s")
def live_summary(ds: str) -> None:
    c = query(COUNTS_SQL, (ds,))[0]
    cols = st.columns(5)
    for col, (label, key) in zip(cols, [("OK", "ok"), ("NG", "ng"), ("REVIEW 대기", "review"),
                                        ("미판정(MISSED·FAILED)", "unjudged"), ("진행 중", "in_flight")]):
        col.metric(label, c[key])
    st.dataframe(pd.DataFrame(query(LATEST_SQL, (ds,))), width="stretch", hide_index=True)


def review_form(ins: dict) -> None:
    st.subheader("REVIEW 수동 재판정")
    with st.form(f"review-{ins['inspection_id']}"):
        result = st.radio("재판정 결과", ["OK", "NG"], horizontal=True)
        operator = st.text_input("작업자명 (필수)")
        reason = st.text_input("사유 (필수)")
        if st.form_submit_button("재판정 저장"):
            if not operator.strip() or not reason.strip():
                st.error("작업자명과 사유는 필수입니다.")
            else:
                ok, msg = api_post(f"/products/{ins['product_id']}/manual-judgement", {
                    "prev_inspection_id": ins["inspection_id"], "result": result,
                    "operator": operator, "reason": reason})
                (st.success if ok else st.error)(msg)


def page_live() -> None:
    st.header("실시간 검사")
    st.caption("실물 더미 샘플 내 기능 검증 — 통계적 성능 보장이 아니다.")
    ds = st.selectbox("dataset", datasets() or ["LIVE"], index=0, key="live_ds")
    live_summary(ds)
    rows = query("""SELECT i.inspection_id, i.product_id, i.result, i.method, i.image_path, i.inferred_at,
                           s.status AS image_status
                    FROM inspection i LEFT JOIN v_image_status s ON s.inspection_id = i.inspection_id
                    WHERE i.dataset_id = %s AND i.method = 'AI' ORDER BY i.inspection_id DESC LIMIT 50""", (ds,))
    if not rows:
        st.info("검사 결과가 없습니다.")
        return
    pick = st.selectbox("검사 선택 (최근 50건)", rows,
                        format_func=lambda r: f"{r['inspection_id']} · {r['product_id']} · {r['result']}")
    defects = query("SELECT * FROM defect WHERE inspection_id = %s ORDER BY score DESC", (pick["inspection_id"],))
    left, right = st.columns([3, 2])
    img = load_image(pick["image_path"])
    with left:
        if img is None:
            st.warning("이미지를 읽을 수 없습니다 (파일 없음 또는 images 폴더 밖).")
        else:
            st.image(draw_boxes(img, defects), caption=f"{pick['image_path']} · 이미지 상태 {pick['image_status'] or '미점검'}")
    with right:
        st.dataframe(pd.DataFrame(defects).drop(columns=["defect_id", "inspection_id"], errors="ignore"),
                     width="stretch", hide_index=True)
        pending = query("SELECT 1 FROM inspection WHERE product_id = %s AND is_final", (pick["product_id"],))
        if pick["result"] == "REVIEW" and not pending:
            review_form(pick)
        elif pick["result"] == "REVIEW":
            st.info("이미 최종 판정(수동)이 있는 제품입니다.")


# ---------- 2. 환경·SPC ----------
def page_spc() -> None:
    st.header("환경·SPC")
    ds = st.selectbox("dataset", datasets() or ["LIVE"], key="spc_ds")
    eqs = [r["equipment_id"] for r in query("SELECT equipment_id FROM equipment ORDER BY 1")]
    eq = st.selectbox("설비", eqs)
    metrics = query("""SELECT metric FROM (SELECT DISTINCT metric FROM sensor_reading WHERE dataset_id = %s AND equipment_id = %s
                       UNION SELECT DISTINCT param FROM process_param WHERE dataset_id = %s AND equipment_id = %s) m
                       ORDER BY 1""", (ds, eq, ds, eq))
    if not metrics:
        st.info("이 설비의 측정값이 없습니다.")
        return
    metric = st.selectbox("측정 항목", [m["metric"] for m in metrics])
    n = st.slider("최근 점 수", 100, 5000, 1000, 100)
    df = pd.DataFrame(query(
        """SELECT event_ts, value FROM sensor_reading WHERE dataset_id = %s AND equipment_id = %s AND metric = %s
           UNION ALL SELECT event_ts, actual_value FROM process_param WHERE dataset_id = %s AND equipment_id = %s
           AND param = %s ORDER BY event_ts DESC LIMIT %s""", (ds, eq, metric, ds, eq, metric, n)))
    if df.empty:
        st.info("데이터가 없습니다.")
        return
    lim = limits_for(eq, metric, control_limits())
    lines = {"규격 하한": lim.spec_lo, "규격 상한": lim.spec_hi,
             "관리 중심": lim.mean,
             "관리 하한(-3σ)": lim.mean - 3 * lim.sigma if lim.mean is not None and lim.sigma else None,
             "관리 상한(+3σ)": lim.mean + 3 * lim.sigma if lim.mean is not None and lim.sigma else None}
    rules = pd.DataFrame([{"선": k, "y": v} for k, v in lines.items() if v is not None])
    base = alt.Chart(df).mark_line().encode(x="event_ts:T", y=alt.Y("value:Q", scale=alt.Scale(zero=False)))
    chart = base
    if not rules.empty:
        chart += alt.Chart(rules).mark_rule(strokeDash=[4, 4]).encode(y="y:Q", color="선:N")
    st.altair_chart(chart, width="stretch")
    if not control_limits():
        st.caption("관리 한계는 데이터셋 A로 산출한 뒤 표시된다 (아직 산출 전: 규격 한계만).")
    st.subheader("Alert")
    st.dataframe(pd.DataFrame(query(
        """SELECT alert_id, equipment_id, metric, rule, start_ts, end_ts, detected_at FROM alert
           WHERE dataset_id = %s AND equipment_id = %s ORDER BY start_ts DESC LIMIT 100""", (ds, eq))),
        width="stretch", hide_index=True)


# ---------- 3. 원인 분석 ----------
def page_analysis() -> None:
    st.header("원인 분석")
    st.info("같은 설비·공급업체 안에서 시간이 지나도 성능이 유지되는지에 대한 기능 검증")
    st.warning("시연 B는 주입한 패턴을 찾는지 확인하는 기능 검증이며 실제 공정의 원인 분석 성능이 아님")
    ds_list = datasets(("A", "B", "B_SHUFFLE"))
    if not ds_list:
        st.info("A/B 데이터셋이 아직 없습니다.")
        return
    ds = st.selectbox("dataset", ds_list)
    models = query("""SELECT model_id, model_type, feature_version, created_at FROM model_registry
                      WHERE model_type IN ('CATBOOST', 'IFOREST') AND train_dataset_id = %s
                      ORDER BY created_at DESC""", (ds,))
    if not models:
        st.info("이 데이터셋으로 학습한 모델이 없습니다.")
        return
    model = st.selectbox("모델", models, format_func=lambda m: f"{m['model_id']} ({m['model_type']})")
    ev = query("SELECT split, metrics, threshold, evaluated_at FROM model_evaluation WHERE model_id = %s "
               "ORDER BY eval_id", (model["model_id"],))
    st.subheader("모델 지표")
    for e in ev:
        st.markdown(f"**{e['split']}** (threshold {e['threshold']})")
        st.json(e["metrics"], expanded=False)
    preds = query("""SELECT p.prediction_id, f.product_id, p.score, p.shap_top, p.created_at
                     FROM prediction p JOIN feature_snapshot f ON f.snapshot_id = p.snapshot_id
                     WHERE p.model_id = %s ORDER BY p.prediction_id DESC LIMIT 2000""", (model["model_id"],))
    if not preds:
        st.info("예측 결과가 없습니다.")
        return
    feat: dict[str, list[float]] = {}
    for p in preds:
        for name, val, _ in normalize_shap(p["shap_top"]):
            feat.setdefault(name, []).append(abs(val))
    # 상관 묶음 순위는 예측 행이 아니라 test 평가(12장 묶음 단위 판정)에 있다
    test_ev = next((e["metrics"] for e in ev if e["split"] == "test"), {})
    groups = {f"{g['head']} (+{len(g.get('members', [])) - 1})": g["score"] for g in test_ev.get("shap_groups", [])}
    c1, c2 = st.columns(2)
    for col, title, s in ((c1, "SHAP Top 변수 (예측별 |SHAP| 평균)",
                           pd.Series({k: sum(v) / len(v) for k, v in feat.items()})),
                          (c2, "SHAP 묶음 (test 평균 |SHAP| 합)", pd.Series(groups, dtype=float))):
        with col:
            st.subheader(title)
            s = s.sort_values(ascending=False).head(10)
            st.bar_chart(s) if not s.empty else st.caption("해당 정보 없음")
    st.subheader("예측 (최근 2000건 중 점수 상위)")
    top = pd.DataFrame(preds).drop(columns=["shap_top"]).sort_values("score", ascending=False).head(50)
    st.dataframe(top, width="stretch", hide_index=True)


# ---------- 4. 리포트 ----------
def page_reports() -> None:
    st.header("리포트")
    rows = query("SELECT report_id, dataset_id, period_start, period_end, fallback_used, created_at FROM report "
                 "ORDER BY report_id DESC LIMIT 50")
    if not rows:
        st.info("리포트가 없습니다.")
        return
    pick = st.selectbox("리포트", rows, format_func=lambda r: f"#{r['report_id']} · {r['dataset_id']} · {r['created_at']:%Y-%m-%d %H:%M}")
    r = query("SELECT * FROM report WHERE report_id = %s", (pick["report_id"],))[0]
    st.markdown(f"**dataset** {r['dataset_id']} · **기간** {r['period_start']} ~ {r['period_end']} · "
                f"**model** {r['model_id']} · **LLM** {r['llm_model']} · **prompt** {r['prompt_version']} · "
                f"**input_hash** `{r['input_hash'][:12]}`")
    st.warning("검증되지 않은 가설: 아래 내용은 원인 후보에 대한 가설이며 인과관계를 확정하지 않는다.")
    if r["fallback_used"]:
        st.error("템플릿 대체본(fallback_used = true): LLM 출력이 검증을 통과하지 못했다.")
    errs = r["validation_errors"]
    if errs:
        st.subheader("검증 오류")
        st.json(errs)
    st.markdown(r["body"])
    if r["raw_response"]:
        with st.expander("LLM 원본 응답"):
            st.code(r["raw_response"])
    revs = query("SELECT reviewer, verdict, rubric, reviewed_at FROM report_review WHERE report_id = %s "
                 "ORDER BY review_id", (r["report_id"],))
    if revs:
        st.subheader("사람 검토 이력")
        st.dataframe(pd.DataFrame(revs).astype({"rubric": str}), width="stretch", hide_index=True)
    with st.form(f"report-review-{r['report_id']}"):
        reviewer = st.text_input("검토자명 (필수)")
        rubric = {k: st.checkbox(k) for k in ("데이터 일치", "인과 단정 없음", "근거 참조 존재")}
        verdict = st.radio("판정", ["PASS", "FAIL"], horizontal=True)
        if st.form_submit_button("검토 저장"):
            if not reviewer.strip():
                st.error("검토자명은 필수입니다.")
            else:
                ok, msg = api_post(f"/reports/{r['report_id']}/review",
                                   {"reviewer": reviewer, "verdict": verdict, "rubric": rubric})
                (st.success if ok else st.error)(msg)


# ---------- 5. 운영 ----------
@st.fragment(run_every="10s")
def ops_status() -> None:
    st.subheader("프로세스 heartbeat")
    hb = pd.DataFrame(query("SELECT process_name, pid, status, started_at, heartbeat_at, "
                            "round(EXTRACT(EPOCH FROM now() - heartbeat_at)::numeric, 0) AS age_s "
                            "FROM process_heartbeat ORDER BY 1"))
    st.dataframe(hb, width="stretch", hide_index=True)
    c1, c2 = st.columns(2)
    c1.subheader("inspection_job 상태")
    c1.dataframe(pd.DataFrame(query("SELECT state, count(*) AS n FROM inspection_job GROUP BY 1 ORDER BY 1")),
                 hide_index=True)
    c2.subheader("job_run 상태")
    c2.dataframe(pd.DataFrame(query("SELECT job_name, state, count(*) AS n FROM job_run GROUP BY 1, 2 ORDER BY 1, 2")),
                 hide_index=True)


def review_table(kind: str, sql: str, id_col: str) -> None:
    rows = query(sql)
    pending = [r for r in rows if r["reviewed_by"] is None]
    st.markdown(f"**{kind}** 전체 {len(rows)}건 · 미처리 {len(pending)}건")
    st.dataframe(pd.DataFrame(rows).astype({"payload": str}) if rows else pd.DataFrame(),
                 width="stretch", hide_index=True)
    if not pending:
        return
    with st.form(f"msg-{kind}"):
        target = st.selectbox("확인할 건", [r[id_col] for r in pending])
        reviewer = st.text_input("처리자 (필수)")
        action = st.text_input("조치 (필수)")
        note = st.text_input("메모")
        if st.form_submit_button("확인 처리"):
            ok, msg = api_post("/message-reviews", {"target_type": kind, "target_id": target,
                                                    "reviewer": reviewer, "action": action, "note": note or None})
            (st.success if ok else st.error)(msg)


def page_ops() -> None:
    st.header("운영")
    ops_status()
    st.subheader("충돌·격리 메시지")
    review_table("CONFLICT", """SELECT c.conflict_id, c.msg_id, c.topic, c.payload, c.received_ts, r.reviewed_by, r.action
        FROM mqtt_message_conflict c LEFT JOIN message_review r ON r.target_type = 'CONFLICT'
        AND r.target_id = c.conflict_id ORDER BY c.conflict_id DESC LIMIT 200""", "conflict_id")
    review_table("QUARANTINE", """SELECT q.quarantine_id, q.topic, q.reason, q.payload, q.received_ts, r.reviewed_by, r.action
        FROM message_quarantine q LEFT JOIN message_review r ON r.target_type = 'QUARANTINE'
        AND r.target_id = q.quarantine_id ORDER BY q.quarantine_id DESC LIMIT 200""", "quarantine_id")
    st.subheader("백업 이력")
    bl = query("SELECT backup_id, started_at, finished_at, status, attempt, total_bytes, error FROM backup_log "
               "ORDER BY backup_id DESC LIMIT 20")
    if bl and bl[0]["status"] == "FAILED":
        st.error(f"최근 백업 실패: {bl[0]['error']}")
    elif not bl:
        st.warning("백업 기록이 없습니다.")
    st.dataframe(pd.DataFrame(bl), width="stretch", hide_index=True)


PAGES = {"실시간 검사": page_live, "환경·SPC": page_spc, "원인 분석": page_analysis,
         "리포트": page_reports, "운영": page_ops}
choice = st.sidebar.radio("화면", list(PAGES))
PAGES[choice]()
