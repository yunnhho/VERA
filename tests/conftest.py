"""테스트는 운영 DB(pilot)가 아니라 pilot_test에 쓴다 (append-only라 운영 DB에 남으면 지울 수 없다).
준비: scripts\\reset_db.ps1 -Database pilot_test
"""
import os

os.environ["PILOT_DB_DSN"] = os.environ.get(
    "PILOT_TEST_DB_DSN", "host=localhost port=5432 dbname=pilot_test user=pilot_app")
