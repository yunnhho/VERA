"""P5 공용: 캐시된 DB 연결(읽기), P4 API 호출(쓰기), heartbeat 스레드, bbox overlay, SHAP 정규화."""
from __future__ import annotations

import logging
import os
import threading
from pathlib import Path

import psycopg
import requests
import streamlit as st
from PIL import Image, ImageDraw
from psycopg.rows import dict_row

from pilot.config import section

log = logging.getLogger("p5_ui")
API_URL = os.environ.get("PILOT_API_URL", "http://127.0.0.1:8000")
HEARTBEAT_S = 10
DECISION_COLOR = {"NG": "red", "REVIEW": "orange", "IGNORED": "gray"}


# ---------- DB (읽기 전용 용도) ----------
@st.cache_resource
def _conn_holder() -> dict:
    return {"conn": None, "lock": threading.Lock()}


def _connect() -> psycopg.Connection:
    return psycopg.connect(section("db")["dsn"], autocommit=True, row_factory=dict_row,
                           options="-c search_path=pilot -c timezone=UTC")


def query(sql: str, params: tuple = ()) -> list[dict]:
    """캐시된 연결 하나를 세션들이 공유한다(lock으로 직렬화). 끊기면 한 번 재연결한다."""
    h = _conn_holder()
    with h["lock"]:
        for attempt in (1, 2):
            try:
                if h["conn"] is None or h["conn"].closed:
                    h["conn"] = _connect()
                return h["conn"].execute(sql, params).fetchall()
            except psycopg.OperationalError:
                h["conn"] = None
                if attempt == 2:
                    raise
    return []


# ---------- P4 API (쓰기) ----------
def api_post(path: str, body: dict) -> tuple[bool, str]:
    try:
        r = requests.post(f"{API_URL}{path}", json=body, timeout=10)
    except requests.RequestException as e:
        return False, f"P4 API 연결 실패: {e}"
    if r.status_code < 300:
        return True, "저장했습니다."
    try:
        detail = r.json().get("detail", r.text)
    except ValueError:
        detail = r.text
    return False, f"{r.status_code}: {detail}"


# ---------- heartbeat (ProcessGuard 대신 최소 구현: READY는 한 번) ----------
_HB_SQL = """INSERT INTO process_heartbeat (process_name, pid, status, started_at, heartbeat_at)
             VALUES ('p5_ui', %s, %s, now(), now())
             ON CONFLICT (process_name) DO UPDATE SET pid = EXCLUDED.pid, status = EXCLUDED.status,
               heartbeat_at = now(),
               started_at = CASE WHEN EXCLUDED.status = 'STARTING' THEN now() ELSE process_heartbeat.started_at END"""


def _beat() -> None:
    conn = None
    while True:
        try:
            if conn is None or conn.closed:
                conn = _connect()
                conn.execute(_HB_SQL, (os.getpid(), "STARTING"))
                conn.execute(_HB_SQL, (os.getpid(), "READY"))
            else:
                conn.execute("UPDATE process_heartbeat SET heartbeat_at = now() "
                             "WHERE process_name = 'p5_ui' AND pid = %s", (os.getpid(),))
        except Exception:
            log.exception("p5 heartbeat 실패")
            conn = None
        threading.Event().wait(HEARTBEAT_S)


@st.cache_resource
def start_heartbeat() -> threading.Thread:
    t = threading.Thread(target=_beat, name="p5-heartbeat", daemon=True)
    t.start()
    return t


# ---------- 이미지 ----------
def load_image(path_str: str | None) -> Image.Image | None:
    """images 디렉터리 안의 파일만 읽는다 (P4와 같은 규칙)."""
    if not path_str:
        return None
    root = Path(section("paths")["images"]).resolve()
    p = Path(path_str)
    full = (p if p.is_absolute() else root / p).resolve()
    if not full.is_relative_to(root) or not full.is_file():
        return None
    return Image.open(full).convert("RGB")


def draw_boxes(img: Image.Image, defects: list[dict]) -> Image.Image:
    out = img.copy()
    d = ImageDraw.Draw(out)
    for x in defects:
        c = DECISION_COLOR.get(x["decision"], "gray")
        d.rectangle([x["x1"], x["y1"], x["x2"], x["y2"]], outline=c, width=3)
        d.text((x["x1"] + 3, max(0, x["y1"] - 12)), f"{x['class_name']} {x['score']:.2f}", fill=c)
    return out


# ---------- SHAP ----------
def normalize_shap(obj) -> list[tuple[str, float, str | None]]:
    """shap_top 형태가 [{feature, shap|value, group}] / [[name, value]] / {name: value} 어느 쪽이든 받는다."""
    items = obj.items() if isinstance(obj, dict) else obj if isinstance(obj, list) else []
    out: list[tuple[str, float, str | None]] = []
    for it in items:
        try:
            if isinstance(it, dict):
                name = str(it.get("feature") or it.get("name"))
                val = it.get("shap", it.get("value", it.get("mean_abs")))
                out.append((name, float(val), it.get("group")))
            else:
                out.append((str(it[0]), float(it[1]), None))
        except (TypeError, ValueError, IndexError):
            continue
    return out
