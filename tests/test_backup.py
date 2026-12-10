import json
from pathlib import Path

import pytest

from pilot.ops import backup


@pytest.fixture
def src(tmp_path) -> dict[str, Path]:
    d = tmp_path / "images"
    d.mkdir()
    (d / "a.png").write_bytes(b"aaa")
    (d / "sub").mkdir()
    (d / "sub" / "b.png").write_bytes(b"bbbb")
    return {"images": d}


def test_complete_backup_verifies(tmp_path, src):
    final = backup.run(tmp_path / "bk", src, dump=False, record=False)
    assert final is not None and (final / "COMPLETE").is_file()
    assert backup.verify(final) == []
    assert backup.latest_complete(tmp_path / "bk") == final


def test_interrupted_backup_is_not_complete(tmp_path, src, monkeypatch):
    def boom(*a):
        raise RuntimeError("interrupted before COMPLETE")
    monkeypatch.setattr(backup, "_write_complete", boom)
    assert backup.run(tmp_path / "bk", src, dump=False, record=False) is None
    assert backup.latest_complete(tmp_path / "bk") is None  # 3회 재시도 후에도 유효한 백업 없음


def test_killed_midway_partial_is_invalid(tmp_path, src):
    work = tmp_path / "bk" / "x.partial"
    work.mkdir(parents=True)
    extra = backup.copy_assets(work, src, dump=False)
    backup.build_manifest(work, extra)  # COMPLETE 이전에 죽은 상황
    assert "COMPLETE marker missing" in backup.verify(work)[0]
    assert backup.latest_complete(tmp_path / "bk") is None


def test_verify_detects_tamper_missing_and_extra(tmp_path, src):
    final = backup.run(tmp_path / "bk", src, dump=False, record=False)
    f = final / "files" / "images" / "a.png"
    f.write_bytes(b"xxx")  # 같은 크기, 다른 내용
    assert backup.verify(final) == ["mismatch: files/images/a.png"]
    f.unlink()
    assert backup.verify(final) == ["missing: files/images/a.png"]
    (final / "files" / "images" / "new.png").write_bytes(b"1")
    assert any(p.startswith("unlisted") for p in backup.verify(final))


def test_manifest_tamper_detected(tmp_path, src):
    final = backup.run(tmp_path / "bk", src, dump=False, record=False)
    m = json.loads((final / "manifest.json").read_text(encoding="utf-8"))
    m["files"][0]["sha256"] = "0" * 64
    (final / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    assert backup.verify(final) == ["manifest hash mismatch"]


def test_unavailable_target_returns_none(tmp_path, src):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    assert backup.run(blocker / "sub", src, dump=False, record=False) is None


def test_db_dumped_before_image_files_copied(tmp_path, monkeypatch):
    """운영 중 백업: 덤프 뒤에 파일을 복사해야 덤프가 참조하는 이미지가 모두 백업에 들어간다."""
    from pilot.ops import backup as bk
    order = []
    monkeypatch.setattr(bk, "_dataset_params", lambda out: order.append("params"))
    monkeypatch.setattr(bk, "_count_tables", lambda: {})
    monkeypatch.setattr(bk, "_pg_dump", lambda out: order.append("dump"))
    monkeypatch.setattr(bk, "_registry_artifacts", lambda: [])
    monkeypatch.setattr(bk, "_copy_tree", lambda src, dst: order.append(f"copy:{dst.name}"))
    bk.copy_assets(tmp_path, {"images": tmp_path / "img"}, dump=True)
    assert order.index("dump") < order.index("copy:images")
