# Ollama 서버를 CPU 전용(GPU 숨김), BELOW_NORMAL 우선순위로 띄운다. (설계서 3장, 11.3)
# 트레이 앱(ollama app.exe)이 GPU 모드로 띄운 서버가 있으면 먼저 내린다.
$ErrorActionPreference = 'Stop'
$exe = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
$log = Join-Path $env:LOCALAPPDATA 'Ollama\server-cpu.log'

Get-Process 'ollama app', 'ollama' -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 1

$env:CUDA_VISIBLE_DEVICES = '-1'
$env:OLLAMA_HOST = '127.0.0.1:11434'
$env:OLLAMA_VULKAN = '0'
$p = Start-Process -FilePath $exe -ArgumentList 'serve' -WindowStyle Hidden -PassThru `
    -RedirectStandardError $log
$p.PriorityClass = 'BelowNormal'

for ($i = 0; $i -lt 30; $i++) {
    try { Invoke-RestMethod http://127.0.0.1:11434/api/version -TimeoutSec 1 | Out-Null; Write-Output "ollama CPU ready pid=$($p.Id)"; exit 0 }
    catch { Start-Sleep -Seconds 1 }
}
Write-Error 'ollama did not become ready in 30s'
