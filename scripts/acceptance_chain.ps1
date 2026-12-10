# 장시간 검수 체인: 2h 연속 운영 -> 추론 지연 벤치(P2 정지 상태) -> 8h 연속 운영.
# Claude Code 셸과 분리해 실행한다 (메모리 압박 시 셸 정리 대상에서 빠지도록):
#   Start-Process pwsh -ArgumentList '-NoProfile','-File','scripts\acceptance_chain.ps1' -WindowStyle Hidden
# 진행: var\logs\acceptance_chain.log
$ErrorActionPreference = 'Continue'
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:PYTHONUTF8 = '1'
$py = '.venv\Scripts\python.exe'
$log = 'var\logs\acceptance_chain.log'

function Invoke-Step([string]$name, [string[]]$pyArgs, [string]$out) {
    Add-Content $log "$(Get-Date -Format s) START $name"
    & $py @pyArgs *> $out
    Add-Content $log "$(Get-Date -Format s) END $name exit=$LASTEXITCODE"
}

Invoke-Step 'longrun_2h' @('-m', 'tools.longrun', '--hours', '2', '--interval-min', '10', '--tag', '2h') 'var\logs\longrun_2h.log'
Invoke-Step 'infer_bench' @('-m', 'tools.phase0_bench', 'infer', '--model', 'var/models/rtdetr/rtdetr-20261209-070319',
                            '--images', 'var/camera_feed', '--tag', '_accept') 'var\logs\infer_bench.log'
Invoke-Step 'longrun_8h' @('-m', 'tools.longrun', '--hours', '8', '--interval-min', '60', '--tag', '8h') 'var\logs\longrun_8h.log'
Add-Content $log "$(Get-Date -Format s) CHAIN DONE"
