import uuid

import pytest

from pilot import db
from pilot.analysis import jobrun

pytestmark = pytest.mark.db


def state(run_id):
    with db.tx() as c:
        return c.execute("SELECT state FROM job_run WHERE run_id = %s", (run_id,)).fetchone()["state"]


def test_stale_owner_write_rejected_and_new_run_proceeds():
    name = f"T-{uuid.uuid4().hex[:8]}"
    rid = jobrun.create(name, {"x": 1})
    old = jobrun.claim("w-old", run_id=rid)
    assert old and old.attempt_no == 1
    run_old = jobrun.Run(old, heartbeat_s=3600)
    with run_old.fenced_tx() as c:                       # 살아 있는 동안은 쓰기 가능
        c.execute("UPDATE job_run SET params = params || '{\"ok\": true}' WHERE run_id = %s", (rid,))
    with db.tx() as c:                                   # 일시 정지 흉내: heartbeat/lease 만료
        c.execute("UPDATE job_run SET heartbeat_at = now() - interval '10 min', "
                  "lease_until = now() - interval '5 min' WHERE run_id = %s", (rid,))
    assert rid in jobrun.sweep_stale()
    assert state(rid) == "STALE"
    with pytest.raises(jobrun.LeaseLost):
        with run_old.fenced_tx():
            raise AssertionError("실행되면 안 된다")
    assert jobrun.heartbeat(old) is False and jobrun.finish(old, True) is False

    rid2 = jobrun.create(name)
    new = jobrun.claim("w-new", run_id=rid2)
    assert new and new.attempt_no == 1
    with jobrun.Run(new, heartbeat_s=3600).fenced_tx():
        pass
    with pytest.raises(jobrun.LeaseLost):                # 이전 소유자는 여전히 거부
        with run_old.fenced_tx():
            pass
    rid3 = jobrun.create(name)                           # 같은 job_name RUNNING 중에는 Claim 불가
    assert jobrun.claim("w-3", run_id=rid3) is None
    assert jobrun.finish(new, True) and state(rid2) == "SUCCEEDED"
    assert jobrun.claim("w-3", run_id=rid3) is not None


def test_wrong_attempt_or_worker_is_fenced():
    name = f"T-{uuid.uuid4().hex[:8]}"
    cl = jobrun.claim("w1", run_id=jobrun.create(name))
    fake = jobrun.Claim(cl.run_id, name, cl.attempt_no + 1, "w1", {})
    with pytest.raises(jobrun.LeaseLost):
        with jobrun.Run(fake, heartbeat_s=3600).fenced_tx():
            pass
    assert jobrun.finish(cl, False, "x") and state(cl.run_id) == "FAILED"


def test_heartbeat_not_blocked_by_long_fenced_tx_and_lost_lease_rolls_back():
    name = f"T-{uuid.uuid4().hex[:8]}"
    cl = jobrun.claim("w1", run_id=jobrun.create(name))
    run = jobrun.Run(cl, heartbeat_s=3600)
    with run.fenced_tx() as c:                            # 긴 쓰기 트랜잭션 도중
        c.execute("SET LOCAL lock_timeout = '2s'")
        assert jobrun.heartbeat(cl) is True               # 다른 연결의 heartbeat가 막히지 않는다
    marker = f"T-mark-{uuid.uuid4().hex[:6]}"
    with pytest.raises(jobrun.LeaseLost):
        with run.fenced_tx() as c:
            c.execute("INSERT INTO dataset (dataset_id, kind) VALUES (%s, 'LIVE')", (marker,))
            with db.tx() as c2:                           # 트랜잭션 도중 lease 만료
                c2.execute("UPDATE job_run SET lease_until = now() - interval '1 s' WHERE run_id = %s",
                           (cl.run_id,))
    with db.tx() as c:                                    # 커밋 직전 재확인으로 쓰기 전체가 롤백됐다
        assert c.execute("SELECT 1 FROM dataset WHERE dataset_id = %s", (marker,)).fetchone() is None
