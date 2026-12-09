# 관리자 권한으로 실행: 지정 사용자에게 mosquitto·postgresql-x64-16 서비스의 시작/중지/조회 권한만 준다.
# 장애 주입 테스트(브로커 재시작, DB 중단)용. 원복: scripts\grant_service_control.ps1 -Revoke -Sid <SID>
param([Parameter(Mandatory)][string]$Sid, [switch]$Revoke)
$ErrorActionPreference = 'Stop'
$ace = "(A;;RPWPLCRC;;;$Sid)"
$out = @()
foreach ($svc in 'mosquitto', 'postgresql-x64-16') {
    $sddl = ((sc.exe sdshow $svc) -join '').Trim()
    $new = if ($Revoke) { $sddl.Replace($ace, '') }
           elseif ($sddl.Contains($ace)) { $sddl }
           else { $sddl -replace '^D:', "D:$ace" }
    if ($new -ne $sddl) { sc.exe sdset $svc $new | Out-Null }
    $out += "$svc ok"
}
$out | Out-File (Join-Path $env:TEMP 'grant_service_control.txt')
