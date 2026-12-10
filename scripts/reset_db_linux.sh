#!/usr/bin/env bash
# Linux(Ubuntu) 판 reset_db.ps1. DB를 새로 만든다: 스키마(pilot_schema_v1_5.sql) + 마스터 seed. append-only 데이터까지 모두 지워진다.
# usage: scripts/reset_db_linux.sh pilot_test        (운영 DB pilot 은 scripts/reset_db_linux.sh pilot --confirm)
# postgres 계정 접속은 ~/.pgpass (또는 sudo -u postgres 로 실행)
set -euo pipefail
db="${1:?DB 이름이 필요합니다}"
if [[ "$db" == "pilot" && "${2:-}" != "--confirm" ]]; then echo "운영 DB(pilot) 초기화는 --confirm 이 필요합니다" >&2; exit 1; fi
root="$(cd "$(dirname "$0")/.." && pwd)"
psql_pg() { psql -w -q -U postgres -h localhost -v ON_ERROR_STOP=1 "$@"; }
if [[ -z "$(psql -w -U postgres -h localhost -d postgres -Atc "select 1 from pg_database where datname='$db'")" ]]; then
  createdb -w -U postgres -h localhost "$db"
fi
psql_pg -d "$db" -c "SET client_min_messages=warning" -f "$root/pilot_schema_v1_5.sql" >/dev/null
psql_pg -d "$db" -f "$root/sql/seed_master.sql" >/dev/null
psql_pg -d "$db" -c "GRANT CONNECT ON DATABASE $db TO pilot_app" >/dev/null
echo "$db reset OK"
