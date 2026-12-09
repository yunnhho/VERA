from datetime import datetime, timedelta, timezone

from pilot.rules import AlertTracker, Limits, compute_control_limits

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def feed_all(tr: AlertTracker, values: list[float]):
    evs = []
    for i, v in enumerate(values):
        ts = T0 + timedelta(seconds=10 * i)
        evs += [(e.kind, e.rule, (e.ts - T0).seconds // 10) for e in tr.feed(ts, v, ts)]
    return evs


def test_spec_violation_opens_and_closes_one_alert():
    tr = AlertTracker(Limits(spec_lo=0, spec_hi=10))
    assert feed_all(tr, [5, 11, 12, 5]) == [("open", "SPEC", 1), ("close", "SPEC", 3)]


def test_cl3s_and_run8_need_control_limits():
    tr = AlertTracker(Limits(mean=0, sigma=1))
    evs = feed_all(tr, [0.5] * 8 + [-0.5, 4])
    assert ("open", "RUN8", 0) in evs and ("close", "RUN8", 8) in evs
    assert ("open", "CL3S", 9) in evs


def test_no_control_limits_only_spec():
    tr = AlertTracker(Limits(spec_lo=0, spec_hi=100))
    assert feed_all(tr, [50] * 20) == []


def test_compute_control_limits_skips_small_series():
    out = compute_control_limits({("E", "m"): [1.0, 2.0] * 20, ("E", "x"): [1.0] * 5})
    assert set(out) == {"E|m"} and abs(out["E|m"]["mean"] - 1.5) < 1e-9
