from pilot.analysis.split import LotInfo, manifest_of, split_lots


def lots(n=60, size=45, ng=0.1):
    return [LotInfo(f"L{i:03d}", 1000.0 * i, size, int(size * ng)) for i in range(n)]


def test_lots_never_cross_splits_and_time_ordered():
    res = split_lots(lots())
    all_ids = [x for k in ("train", "val", "test") for x in res.lots[k]]
    assert len(all_ids) == len(set(all_ids)) == 60
    assert all_ids == sorted(all_ids)          # 시간순: train < val < test
    assert not res.violations


def test_ratios_within_tolerance():
    res = split_lots(lots(n=200, size=40))
    total = sum(res.counts.values())
    for k, t in (("train", 0.70), ("val", 0.15), ("test", 0.15)):
        assert abs(res.counts[k] / total - t) <= 0.05


def test_large_lots_violate_and_are_reported():
    res = split_lots(lots(n=3, size=100))
    assert res.violations


def test_ng_rate_skew_reported():
    ls = lots()
    ls[-1] = LotInfo("L059", 59000.0, 45, 45)
    ls[-2] = LotInfo("L058", 58000.0, 45, 45)
    assert any("NG 비율" in v for v in split_lots(ls).violations)


def test_manifest_hash_is_deterministic():
    a = manifest_of(split_lots(lots()), {"dataset_id": "x"})[1]
    assert a == manifest_of(split_lots(lots()), {"dataset_id": "x"})[1]
    assert a != manifest_of(split_lots(lots()), {"dataset_id": "y"})[1]
