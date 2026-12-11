<#
  Launcher behind 试玩.cmd: prepares the venv, optionally rebuilds the client, picks a free port
  and starts the backend, then prints the /3d/ and /replay/ links.
#>
param(
    [string]$Slot = "",
    [int]$Port = 0,
    [switch]$Rebuild,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "[setup] 创建虚拟环境 .venv ..." -ForegroundColor Cyan
    python -m venv .venv
    & $python -m pip install --upgrade pip --quiet
    & $python -m pip install -r requirements.txt --quiet
}

$dist = Join-Path $root "frontend-3d\dist\index.html"
if ($Rebuild -or -not (Test-Path $dist)) {
    Write-Host "[build] 正在打包 3D 前端 ..." -ForegroundColor Cyan
    Push-Location (Join-Path $root "frontend-3d")
    try {
        if (-not (Test-Path "node_modules")) {
            npm.cmd ci --no-audit --no-fund
            if ($LASTEXITCODE -ne 0) { throw "Frontend dependency installation failed." }
        }
        npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." }
    } finally {
        Pop-Location
    }
}

function Test-PortFree([int]$candidate) {
    $listener = $null
    try {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $candidate)
        $listener.Start()
        return $true
    } catch {
        return $false
    } finally {
        if ($listener) { $listener.Stop() }
    }
}

if ($Port -eq 0) {
    $Port = 8000
    while (-not (Test-PortFree $Port)) { $Port++ }
} elseif (-not (Test-PortFree $Port)) {
    throw "Port $Port is already in use. Run without -Port to start a new game on a free port."
}

$env:PYTHONIOENCODING = "utf-8"
$modelDisplay = & $python -c "from backend.config import load_llm_config; c=load_llm_config(for_game=True); print(' '.join(filter(None, (c.provider, c.model))))"
if ($LASTEXITCODE -ne 0) { throw "Game model configuration could not be loaded." }

Write-Host ""
Write-Host "  星海假日 · 跨界万事屋" -ForegroundColor Yellow
Write-Host "  ---------------------------------------------"
Write-Host "  试玩入口 : http://127.0.0.1:$Port/3d/"
Write-Host "  双屏回放 : http://127.0.0.1:$Port/replay/"
Write-Host ("  模型提供 : {0}" -f $modelDisplay)
if ($Slot) {
    Write-Host "  存档     : saves\town-$Slot.sqlite3（命名存档，自动续玩）"
} else {
    Write-Host "  存档     : 临时局（刷新网页不丢，关服即焚）"
}
Write-Host "  操作     : 点击场景后移动鼠标环顾 / WASD 移动 / 按住右键快跑 / 按住 Alt 使用光标 / E 对话 / F 地标 / G 圆桌 / Tab 视角 / Esc 释放鼠标"
Write-Host "  ---------------------------------------------"
Write-Host "  Ctrl+C 结束" -ForegroundColor DarkGray
Write-Host ""

if (-not $NoBrowser) {
    Start-Job -ScriptBlock {
        param($origin, $expected)
        $deadline = (Get-Date).AddSeconds(30)
        while ((Get-Date) -lt $deadline) {
            try {
                $runtime = Invoke-RestMethod -Uri "$origin/api/runtime" -TimeoutSec 2 -ErrorAction Stop
                if (("$($runtime.provider) $($runtime.model)").Trim() -eq $expected) {
                    Start-Process "$origin/3d/"
                    return
                }
            } catch { }
            Start-Sleep -Milliseconds 300
        }
    } -ArgumentList "http://127.0.0.1:$Port", $modelDisplay | Out-Null
}

$arguments = @("-m", "backend.server", "--port", $Port)
if ($Slot) { $arguments += @("--slot", $Slot) }
& $python @arguments
