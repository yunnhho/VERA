# LLM 사람 검토 2차 입력 준비: B seed 6..20 생성·전체 분석(분석마다 report-v2 1건) -> 기존 5개 데이터셋 v2 1건씩 -> 검토 문서.
# Claude Code 셸과 분리 실행:  Start-Process pwsh -ArgumentList '-NoProfile','-File','scripts\llm_review_r2.ps1' -WindowStyle Hidden
# 진행: var\logs\llm_review_r2.log, 단계 로그 var\acceptance\analysis\
$ErrorActionPreference = 'Continue'
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:PYTHONUTF8 = '1'
$log = 'var\logs\llm_review_r2.log'
$ds = @('B_s1', 'B_s2_adj', 'B_s3', 'B_s4', 'B_s5') + (6..20 | ForEach-Object { "B_s$_" })

Add-Content $log "$(Get-Date -Format s) START analysis seeds 6..20"
$env:SEEDS = (6..20) -join ' '
& 'C:\Program Files\Git\bin\bash.exe' tools/acceptance_analysis.sh *> var\logs\llm_review_r2_analysis.log
Add-Content $log "$(Get-Date -Format s) END analysis exit=$LASTEXITCODE"

Add-Content $log "$(Get-Date -Format s) START llm_reports"
& .venv\Scripts\python.exe -m tools.llm_reports --per-dataset 1 @ds *> var\logs\llm_review_r2_reports.log
Add-Content $log "$(Get-Date -Format s) END llm_reports exit=$LASTEXITCODE"
Add-Content $log "$(Get-Date -Format s) CHAIN DONE"
