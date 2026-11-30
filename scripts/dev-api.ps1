# 启动后端 API（M1 裸跑，无需 Docker）
# 用法：右键「用 PowerShell 运行」，或在仓库根目录执行 .\scripts\dev-api.ps1
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)

$py = Join-Path $PWD '_tools\python311\python.exe'
if (-not (Test-Path $py)) {
    Write-Error "找不到 $py —— 运行时目录缺失，请先恢复 _tools/python311"
}

$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'
$env:DB_PATH = Join-Path $PWD '_tools\m1.db'

# 模型通道：aiping 代理为主，官方为备（密钥只从你自己的环境读，本脚本不写密钥）
if (-not $env:DEEPSEEK_BASE_URL) { $env:DEEPSEEK_BASE_URL = 'https://aiping.cn/api/v1' }
if (-not $env:DEEPSEEK_BASE_URL_FALLBACK) { $env:DEEPSEEK_BASE_URL_FALLBACK = 'https://api.deepseek.com' }

# 模型名跟着通道走：aiping 不认 deepseek-chat（会 404 说"不在支持列表"）
if (-not $env:DEEPSEEK_MODEL) {
    if ($env:DEEPSEEK_BASE_URL -match 'aiping\.cn') { $env:DEEPSEEK_MODEL = 'DeepSeek-V4.1-Flash-1017' }
    else { $env:DEEPSEEK_MODEL = 'deepseek-chat' }
}

if ($env:DEEPSEEK_API_KEY) {
    Write-Host "写手：真模型（$env:DEEPSEEK_BASE_URL / $env:DEEPSEEK_MODEL）" -ForegroundColor Green
    Write-Host "  连不上或报 401/404，先跑： .\_tools\python311\python.exe _tools\check_llm.py" -ForegroundColor DarkGray
} else {
    Write-Host "写手：回放占位（未设 DEEPSEEK_API_KEY）" -ForegroundColor Yellow
}

Write-Host "API  → http://127.0.0.1:8000  (docs: /docs)" -ForegroundColor Cyan
& $py -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload
