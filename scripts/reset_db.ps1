# DB를 새로 만든다: 스키마(pilot_schema_v1_5.sql) + 마스터 seed. append-only 데이터까지 모두 지워진다.
# usage: scripts\reset_db.ps1 -Database pilot_test   (운영 DB pilot은 -Database pilot -Confirm)
param([Parameter(Mandatory)][string]$Database, [switch]$Confirm)
$ErrorActionPreference = 'Stop'
if ($Database -eq 'pilot' -and -not $Confirm) { throw '운영 DB(pilot) 초기화는 -Confirm이 필요합니다' }
$bin = 'C:\Program Files\PostgreSQL\16\bin'
$root = Split-Path $PSScriptRoot -Parent
$exists = & "$bin\psql.exe" -w -U postgres -h localhost -d postgres -Atc "select 1 from pg_database where datname='$Database'"
if (-not $exists) { & "$bin\createdb.exe" -w -U postgres -h localhost $Database }
& "$bin\psql.exe" -w -q -U postgres -h localhost -d $Database -v ON_ERROR_STOP=1 -c "SET client_min_messages=warning" -f "$root\pilot_schema_v1_5.sql" | Out-Null
& "$bin\psql.exe" -w -q -U postgres -h localhost -d $Database -v ON_ERROR_STOP=1 -f "$root\sql\seed_master.sql" | Out-Null
& "$bin\psql.exe" -w -q -U postgres -h localhost -d $Database -c "GRANT CONNECT ON DATABASE $Database TO pilot_app" | Out-Null
Write-Output "$Database reset OK"
