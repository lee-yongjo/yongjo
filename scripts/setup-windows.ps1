# Windows 11 에서 Docker 없이 바로 실행하기.
# 사용법 (PowerShell): .\scripts\setup-windows.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "Ollama 가 없습니다. https://ollama.com/download 에서 설치 후 다시 실행하세요." -ForegroundColor Yellow
    exit 1
}
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "Python 3.10+ 이 필요합니다: https://www.python.org/downloads/" -ForegroundColor Yellow
    exit 1
}

if (-not (Test-Path ".venv")) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt

$chatModel = if ($env:LOCALAI_CHAT_MODEL) { $env:LOCALAI_CHAT_MODEL } else { "qwen2.5:7b-instruct" }
foreach ($model in @($chatModel, "nomic-embed-text", "qwen2.5vl:3b")) {
    Write-Host "모델 내려받기: $model"
    ollama pull $model
}

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host ".env 를 만들었습니다. LOCALAI_PASSWORD 를 채우면 로그인 보호가 켜집니다." -ForegroundColor Cyan
}

Write-Host "`n실행: .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000" -ForegroundColor Green
Write-Host "접속: http://localhost:8000"
