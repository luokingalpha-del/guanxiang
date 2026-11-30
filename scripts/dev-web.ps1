# 启动前端（M1 裸跑，无需 Docker）
# 用法：先起 dev-api.ps1，再起本脚本，然后打开 http://127.0.0.1:3000
$ErrorActionPreference = 'Stop'
$web = Join-Path (Split-Path -Parent $PSScriptRoot) 'web'
Set-Location $web

if (-not (Test-Path (Join-Path $web 'node_modules'))) {
    Write-Host "首次运行，先装依赖…" -ForegroundColor Yellow
    npm install --no-audit --no-fund
}

if (-not $env:NEXT_PUBLIC_API_BASE) {
    $env:NEXT_PUBLIC_API_BASE = 'http://127.0.0.1:8000'
}

Write-Host "WEB  → http://127.0.0.1:3000  (API: $env:NEXT_PUBLIC_API_BASE)" -ForegroundColor Cyan
npm run dev
