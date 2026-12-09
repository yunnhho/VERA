import pytest
from fastapi.testclient import TestClient

from pilot import db
from pilot.api import p4
from tests.p4_fixtures import seed_inspection

pytestmark = pytest.mark.db


@pytest.fixture(scope="module")
def client():
    with TestClient(p4.app) as c:
        yield c
    db.close()


def _seed(**kw) -> dict:
    with db.tx() as conn:
        return seed_inspection(conn, **kw)


def _body(prev: int, **over) -> dict:
    return {"prev_inspection_id": prev, "result": "NG", "operator": "kim", "reason": "육안 확인", **over}


def test_manual_rejudgement_then_second_rejected(client):
    s = _seed()
    url = f"/products/{s['product_id']}/manual-judgement"
    r1 = client.post(url, json=_body(s["inspection_id"]))
    assert r1.status_code == 201
    assert client.post(url, json=_body(s["inspection_id"], result="OK")).status_code == 409
    row = {p["product_id"]: p for p in client.get(f"/products?dataset_id={s['dataset_id']}").json()}[s["product_id"]]
    assert row["final_result"] == "NG" and row["final_method"] == "MANUAL"


def test_unfinal_product_is_mipanjeong(client):
    s = _seed()
    rows = client.get(f"/products?dataset_id={s['dataset_id']}").json()
    assert rows[0]["final_result"] == "미판정"
    assert s["inspection_id"] in [q["inspection_id"] for q in client.get("/review-queue?limit=1000").json()]


def test_invalid_prev_rejected(client):
    a, b = _seed(), _seed()
    r = client.post(f"/products/{a['product_id']}/manual-judgement", json=_body(b["inspection_id"]))
    assert r.status_code == 422
    ok = _seed(result="OK")  # AI OK는 REVIEW가 아님
    r = client.post(f"/products/{ok['product_id']}/manual-judgement", json=_body(ok["inspection_id"]))
    assert r.status_code in (409, 422)
    assert client.post(f"/products/{a['product_id']}/manual-judgement", json=_body(99999999)).status_code == 422


@pytest.mark.parametrize("field", ["operator", "reason"])
@pytest.mark.parametrize("value", ["", "   "])
def test_operator_reason_required(client, field, value):
    r = client.post("/products/P-x/manual-judgement", json=_body(1, **{field: value}))
    assert r.status_code == 422


def test_path_traversal_blocked(client, tmp_path):
    s = _seed(image_path="../../Windows/win.ini")
    assert client.get(f"/inspections/{s['inspection_id']}/image").status_code == 403
    s2 = _seed(image_path="C:/Windows/win.ini")
    assert client.get(f"/inspections/{s2['inspection_id']}/image").status_code == 403


def test_resolve_image_allows_inside(tmp_path):
    (tmp_path / "a.png").write_bytes(b"x")
    assert p4.resolve_image("a.png", tmp_path) == (tmp_path / "a.png").resolve()
    with pytest.raises(Exception):
        p4.resolve_image("..\\a.png", tmp_path)


def test_threshold_set_validation(client):
    s = _seed()
    rules = [{"class_name": "scratch", "ng_th": 0.7, "review_th": 0.4},
             {"class_name": "dent", "ng_th": 0.7, "review_th": 0.4, "severity": "CRITICAL"}]
    base = {"model_id": s["model_id"], "operator": "kim", "reason": "튜닝", "rules": rules}
    assert client.post("/threshold-sets", json={**base, "rules": rules[:1]}).status_code == 422  # 클래스 누락
    bad = [{**rules[0], "review_th": 0.9}, rules[1]]
    assert client.post("/threshold-sets", json={**base, "rules": bad}).status_code == 422  # review > ng
    assert client.post("/threshold-sets", json={**base, "operator": " "}).status_code == 422
    assert client.post("/threshold-sets", json=base).status_code == 201


def test_camera_config_append_only_versions(client):
    body = {"device_id": "d", "width": 640, "height": 480, "fps": 10, "operator": "kim", "reason": "t"}
    r = client.post("/camera-configs", json=body)
    assert r.status_code == 201
    assert client.post("/camera-configs", json={**body, "version": r.json()["version"]}).status_code == 409


def test_read_endpoints(client):
    for url in ("/health", "/jobs/status", "/alerts", "/reports", "/processes", "/conflicts", "/quarantine",
                "/threshold-sets", "/camera-configs"):
        assert client.get(url).status_code == 200, url
