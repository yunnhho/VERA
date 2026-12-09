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
