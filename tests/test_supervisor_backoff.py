from pilot.ops.supervisor import Backoff


def test_delay_doubles_from_5_to_cap_300():
    b = Backoff(start=5, max=300, limit=100, window=10_000)
    assert [b.next_delay(t) for t in range(9)] == [5, 10, 20, 40, 80, 160, 300, 300, 300]


def test_gives_up_after_five_restarts_in_ten_minutes():
    b = Backoff()
    assert [b.next_delay(t * 10.0) for t in range(5)] == [5, 10, 20, 40, 80]
    assert b.next_delay(60.0) is None      # 6번째 요청: 10분 안에 5회 초과
    assert b.next_delay(70.0) is None      # 계속 중단


def test_old_restarts_leave_window_and_streak_resets():
    b = Backoff()
    for t in range(5):
        b.next_delay(t * 10.0)
    assert b.next_delay(700.0) == 5        # 창(600s)이 지나 이력과 streak 초기화


def test_failures_spread_out_are_not_limited():
    b = Backoff()
    delays = [b.next_delay(t * 700.0) for t in range(8)]
    assert None not in delays and set(delays) == {5}


def test_http_health_needs_sustained_failure(monkeypatch):
    from pilot.ops import supervisor as sv
    sup = sv.Supervisor.__new__(sv.Supervisor)
    sup.cfg = {"heartbeat_dead_s": 60}
    m = sv.Managed(sv.Spec("p5_ui", ("x",), health_url="http://127.0.0.1:1/"))
    monkeypatch.setattr(sv, "http_ok", lambda url: False)
    assert sup._http_unhealthy(m, 0.0) is None            # 한 번 실패로는 재시작하지 않는다
    assert sup._http_unhealthy(m, 59.0) is None
    assert sup._http_unhealthy(m, 60.0) is not None       # 60초 연속 실패면 이상
    monkeypatch.setattr(sv, "http_ok", lambda url: True)
    assert sup._http_unhealthy(m, 61.0) is None and m.http_fail_since is None
