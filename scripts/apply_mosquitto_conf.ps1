# 관리자 권한으로 실행: config\mosquitto.conf를 설치 폴더에 복사하고 서비스를 재시작한다.
$ErrorActionPreference = 'Stop'
$src = Join-Path $PSScriptRoot '..\config\mosquitto.conf'
$dst = 'C:\Program Files\mosquitto\mosquitto.conf'
New-Item -ItemType Directory -Force 'C:\ProgramData\mosquitto' | Out-Null
if (-not (Test-Path "$dst.orig")) { Copy-Item $dst "$dst.orig" }
Copy-Item $src $dst -Force
Restart-Service mosquitto
(Get-Service mosquitto).Status | Out-File (Join-Path $env:TEMP 'apply_mosquitto_result.txt')
