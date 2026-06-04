# 飞书桥接服务器 启动脚本 (PowerShell)
$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

Write-Host "=========================================="
Write-Host "  飞书桥接服务器"
Write-Host "=========================================="
Write-Host ""

# 检查 .env
if (-not (Test-Path ".env")) {
    Write-Host "[错误] .env 文件不存在！" -ForegroundColor Red
    Write-Host "请复制 .env.example 为 .env 并填入飞书应用配置。"
    Read-Host "按任意键退出"
    exit 1
}

# 激活虚拟环境
if (Test-Path "venv\Scripts\Activate.ps1") {
    . venv\Scripts\Activate.ps1
}

Write-Host "[启动] 正在启动服务器..." -ForegroundColor Green
Write-Host ""

python server.py

Read-Host "按任意键退出"
