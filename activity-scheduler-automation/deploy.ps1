# deploy.ps1 — 一鍵部署共服活動排程表單到機器
#
# 做三件事：
#   1. 在 WSL 重跑 gen-activity-form.py，產出 index.html（放 WSL 的 /tmp/activity-form/，不進 repo；csvdata 或 const.go 改了要做這步）
#   2. scp 把那個 index.html 傳到機器；加 -Server 也傳 activity-form-server.py 並重啟服務
#   3. 從 Windows 敲一次 http://<IP>:<port>/api/all 確認活著
#
# 用法（PowerShell，或直接雙擊 deploy.cmd）：
#   .\deploy.ps1              重跑產生器 + 傳網頁
#   .\deploy.ps1 -Server      另外也傳後台程式並重啟（改了 activity-form-server.py 才需要）
#   .\deploy.ps1 -NoGen       不重跑產生器，只傳上次做好的 index.html
#   .\deploy.ps1 -DryRun      只印出會執行的指令，不真的做
#
# 第一次要先建設定檔 deploy.local.json（不進 git），內容照 deploy.local.json.example。

param(
    [switch]$Server,
    [switch]$NoGen,
    [switch]$DryRun,
    [string]$Config = ''
)

$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot

# ---- 讀設定 ----
if (-not $Config) { $Config = Join-Path $here 'deploy.local.json' }
if (-not (Test-Path $Config)) {
    Write-Host "找不到設定檔：$Config" -ForegroundColor Red
    Write-Host "請複製 deploy.local.json.example 成 deploy.local.json，填入機器 IP 和鑰匙檔路徑。"
    exit 1
}
$cfg = Get-Content $Config -Raw -Encoding UTF8 | ConvertFrom-Json
$ip = $cfg.ip
$key = $cfg.key
$user = if ($cfg.user) { $cfg.user } else { 'root' }
$remoteDir = if ($cfg.remoteDir) { $cfg.remoteDir } else { '/data/activity-form' }
$port = if ($cfg.port) { $cfg.port } else { 8890 }
$service = if ($cfg.service) { $cfg.service } else { 'activity-form' }
if (-not $ip -or -not $key) { Write-Host "設定檔要有 ip 和 key" -ForegroundColor Red; exit 1 }
if (-not $DryRun -and -not (Test-Path $key)) { Write-Host "鑰匙檔不存在：$key" -ForegroundColor Red; exit 1 }

# ---- 本資料夾在 WSL 裡的路徑（給產生器用）----
$wslDistro = 'Ubuntu-22.04'
$prefixPattern = '^\\\\wsl(\.localhost|\$)\\' + [regex]::Escape($wslDistro)
$wslHere = $here -replace $prefixPattern, ''
$wslHere = $wslHere -replace '\\', '/'
if (-not $wslHere.StartsWith('/')) {
    Write-Host "這個腳本要放在 WSL 的 遊戲 repo 裡（\\wsl.localhost\$wslDistro\...），現在在：$here" -ForegroundColor Red
    exit 1
}

function Run($label, $cmd) {
    Write-Host ""
    Write-Host "== $label" -ForegroundColor Cyan
    Write-Host "   $cmd" -ForegroundColor DarkGray
    if ($DryRun) { return }
    Invoke-Expression $cmd
    if ($LASTEXITCODE -ne 0) { throw "$label 失敗（exit $LASTEXITCODE）" }
}

# ---- 1. 產生（做在 WSL 的 /tmp，不放進 repo）----
$wslOut = '/tmp/activity-form/index.html'
$wslPrefix = [regex]::Match($here, $prefixPattern, 'IgnoreCase').Value    # \\wsl.localhost\Ubuntu-22.04
$index = "$wslPrefix\tmp\activity-form\index.html"                        # 同一個檔，Windows 這邊的路徑
if (-not $NoGen) {
    Run "1/3 重跑產生器（WSL）" "wsl -d $wslDistro -- python3 -X utf8 '$wslHere/gen-activity-form.py' --out '$wslOut'"
} else {
    Write-Host "== 1/3 跳過產生器（-NoGen），用上次做好的 $index" -ForegroundColor DarkGray
}
if (-not $DryRun -and -not (Test-Path $index)) { throw "沒有 $index，產生器沒產出（-NoGen 要先不加 -NoGen 跑過一次）" }

# ---- 2. 傳檔 ----
$files = "`"$index`""
if ($Server) { $files += " `"$(Join-Path $here 'activity-form-server.py')`"" }
Run "2/3 scp 傳檔到 ${user}@${ip}:${remoteDir}/" "scp -i `"$key`" $files ${user}@${ip}:${remoteDir}/"

if ($Server) {
    Run "2/3 重啟服務 $service" "ssh -i `"$key`" ${user}@${ip} `"systemctl restart $service && sleep 2 && systemctl status $service --no-pager | head -5`""
}

# ---- 3. 確認 ----
Write-Host ""
Write-Host "== 3/3 從 Windows 敲 http://${ip}:${port}/api/all" -ForegroundColor Cyan
if (-not $DryRun) {
    try {
        $r = Invoke-WebRequest "http://${ip}:${port}/api/all" -UseBasicParsing -TimeoutSec 8
        $j = $r.Content | ConvertFrom-Json
        $acts = @($j.docs | Where-Object { $_.kind -eq 'act' }).Count
        Write-Host "   OK：HTTP $($r.StatusCode)，後台 seq $($j.seq)，活動 $acts 個" -ForegroundColor Green
        Write-Host "   網頁：http://${ip}:${port}/"
    } catch {
        Write-Host "   連不到：$($_.Exception.Message)" -ForegroundColor Red
        Write-Host "   檔案已經傳上去了。連不到通常是安全組沒開 $port，或服務沒起來（ssh 進去 systemctl status $service）。"
        exit 1
    }
}
Write-Host ""
Write-Host "完成" -ForegroundColor Green
