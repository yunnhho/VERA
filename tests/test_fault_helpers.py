import json

from tools.fault_tests import SCENARIOS, append_result, id_diff, read_ids, wait_until


def test_read_ids_offset_and_blank_lines(tmp_path):
    f = tmp_path / "p.csv"
    f.write_text("a\nb\n\nc\n", encoding="utf-8")
    assert read_ids(f) == ["a", "b", "c"]
    assert read_ids(f, 2) == ["c"]
    assert read_ids(tmp_path / "none.csv") == []


def test_id_diff_reports_missing_and_published_dups():
    d = id_diff(["a", "b", "b", "c"], {"a", "b"})
    assert d == {"published": 4, "unique": 3, "published_dups": 1, "missing": ["c"]}


def test_append_result_accumulates(tmp_path):
    p = tmp_path / "x" / "results.json"
    append_result(p, {"name": "a"})
    append_result(p, {"name": "b"})
    assert [r["name"] for r in json.loads(p.read_text(encoding="utf-8"))] == ["a", "b"]


def test_wait_until_returns_value_or_falsy():
    assert wait_until(lambda: 5, 1) == 5
    assert not wait_until(lambda: False, 0.1, 0.05)


def test_ten_scenarios_registered():
    assert len(SCENARIOS) == 10
