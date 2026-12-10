import hashlib
import os
import time
from pathlib import Path

import pytest

from pilot import db
from pilot.ops import integrity as ig
from tests.p4_fixtures import seed_inspection

REQ = {1, 2, 3, 4, 5}
ALLOWED = {1: {"A"}, 2: {"B"}, 3: {"C", "C2"}, 4: {"D"}, 5: {"E"}}


def _v(*steps, eq=None):
    return [{"step_no": s, "equipment_id": (eq or {}).get(s, next(iter(ALLOWED[s])))} for s in steps]


def test_route_ok_and_in_progress_not_flagged():
    assert ig.evaluate_route(_v(1, 2, 3, 4, 5), REQ, ALLOWED, True) == ([], [])
    assert ig.evaluate_route(_v(1, 2), REQ, ALLOWED, False) == ([], [])


def test_route_violations():
    assert "missing_required_step" in ig.evaluate_route(_v(1, 3, 4, 5), REQ, ALLOWED, True)[0]
    assert "missing_required_step" in ig.evaluate_route(_v(1, 2, 3), REQ, ALLOWED, True)[0]
    assert "order_change" in ig.evaluate_route(_v(1, 3, 2, 4, 5), REQ, ALLOWED, True)[0]
    assert "duplicate_visit" in ig.evaluate_route(_v(1, 2, 2, 3, 4, 5), REQ, ALLOWED, True)[0]


def test_unexpected_equipment_is_warning_only():
    v, w = ig.evaluate_route(_v(1, 2, 3, 4, 5, eq={3: "ZZ"}), REQ, ALLOWED, True)
    assert v == [] and w == ["unexpected_equipment:ZZ@3"]


@pytest.mark.db
def test_orphan_quarantined_and_young_tmp_kept(tmp_path):
    images, quar = tmp_path / "img", tmp_path / "q"
    images.mkdir()
    orphan = images / "999999_1.png"
    orphan.write_bytes(b"x")
    young = images / "999999_2.abc.tmp"
    young.write_bytes(b"x")
    with db.tx() as conn:
        moved = ig.check_orphans(conn, images, quar)
    assert len(moved) == 1 and not orphan.exists() and Path(moved[0]).parent == quar
    assert young.exists()  # 10분 안의 tmp는 제외
    old = time.time() - 3600
    os.utime(young, (old, old))
    with db.tx() as conn:
        assert len(ig.check_orphans(conn, images, quar)) == 1


@pytest.mark.db
def test_referenced_file_not_quarantined_and_missing_marked(tmp_path):
    images, quar = tmp_path / "img", tmp_path / "q"
    images.mkdir()
    good = images / "ok.png"
    good.write_bytes(b"data")
    sha = hashlib.sha256(b"data").hexdigest()
    with db.tx() as conn:
        okrow = seed_inspection(conn, image_path="ok.png", sha=sha)
        missing = seed_inspection(conn, image_path="gone.png")
        corrupt = seed_inspection(conn, image_path="bad.png", sha="1" * 64)
    (images / "bad.png").write_bytes(b"other")
    with db.tx() as conn:
        run = ig.start_run(conn)
        assert run is not None
        assert ig.check_orphans(conn, images, quar) == []  # 세 파일 모두 DB가 참조 (gone은 파일 없음)
        for row, ds in ((okrow, okrow), (missing, missing), (corrupt, corrupt)):
            ig.check_records(conn, run, images, dataset_id=ds["dataset_id"])
        status = {k: conn.execute("SELECT status FROM v_image_status WHERE inspection_id = %s",
                                  (v["inspection_id"],)).fetchone()["status"]
                  for k, v in (("ok", okrow), ("missing", missing), ("corrupt", corrupt))}
        ig.finish(conn, run, "SUCCEEDED")
    assert status == {"ok": "OK", "missing": "MISSING", "corrupt": "CORRUPT"}
    assert good.exists()


@pytest.mark.db
def test_second_run_blocked_while_running():
    with db.tx() as conn:
        a = ig.start_run(conn)
        assert a is not None
        assert ig.start_run(conn) is None
        ig.finish(conn, a, "SUCCEEDED")


@pytest.mark.db
def test_synthetic_history_images_are_not_checked(tmp_path):
    """합성 이력(A/B)은 synthetic:// 가상 경로라 파일이 없다. MISSING 으로 표시되면 학습 라벨에서 통째로 빠진다."""
    with db.tx() as conn:
        syn = seed_inspection(conn, image_path="synthetic://B_x/P1.jpg")
        run = ig.start_run(conn)
        assert run is not None
        ig.check_records(conn, run, tmp_path, dataset_id=syn["dataset_id"])
        row = conn.execute("SELECT status FROM v_image_status WHERE inspection_id = %s",
                           (syn["inspection_id"],)).fetchone()
        ig.finish(conn, run, "SUCCEEDED")
    assert row is None
