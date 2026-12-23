# install-windows.ps1 — WorkBuddy 自动签到一键安装（Windows）
#
# 基于 88lin/workbuddy-auto-signin（MIT）修改扩展
# 上游：https://github.com/88lin/workbuddy-auto-signin
# 本仓库：https://github.com/zhaochaohui8628/workbuddy-auto-signin
# 协议：MIT
#
# 签到接口系从桌面端逆向所得，服务端改一版就可能失效——修复会推到上面这个仓库。
#
# 用法：在本仓库目录下，用 PowerShell 运行
#     powershell -ExecutionPolicy Bypass -File .\install-windows.ps1
#
# 云端为主：GitHub Actions 每天北京时间 05:00、18:00 运行完整三任务，失败自动发邮件提醒。
# 本机只负责一件事（零 Token、无窗口、开机错过会自动补跑）：
#   1) WorkBuddyCredentialRenew  每天 09:30        导出本机最新凭据 → 服务端校验 → 自动更新云端 Secret

$ErrorActionPreference = "Stop"

# ====== 一般不用改；自动探测失败时手动填这两个 ======
$ManualPythonw = ""   # 自动探测失败时再手填 pythonw.exe 完整路径
$ManualSignin  = ""   # 例如 C:\Users\You\Desktop\checkin\signin.py
# ====================================================

function Find-Pythonw {
    # 1) PATH 里就有 pythonw
    $c = (Get-Command pythonw -ErrorAction SilentlyContinue).Source
    if ($c -and (Test-Path $c)) { return $c }

    # 2) PATH 里有 python.exe，取同目录的 pythonw
    $py = (Get-Command python -ErrorAction SilentlyContinue).Source
    if ($py) {
        $c = Join-Path (Split-Path $py) "pythonw.exe"
        if (Test-Path $c) { return $c }
    }

    # 3) 常见安装目录（很多 Windows 装机 Python 并不进 PATH，这一步最常命中）
    foreach ($pat in @(
        "C:\Python3*\pythonw.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python3*\pythonw.exe",
        "C:\Program Files\Python3*\pythonw.exe",
        "$env:USERPROFILE\.workbuddy\binaries\python\versions\*\pythonw.exe"
    )) {
        $hit = Get-ChildItem $pat -ErrorAction SilentlyContinue |
               Sort-Object FullName -Descending | Select-Object -First 1
        if ($hit) { return $hit.FullName }
    }

    # 4) py 启动器（装在 C:\Windows，几乎总在）
    $launcher = Join-Path $env:SystemRoot "py.exe"
    if (Test-Path $launcher) {
        try {
            $exe = (& $launcher -3 -c "import sys;print(sys.executable)" 2>$null | Select-Object -Last 1)
            if ($exe) {
                $c = Join-Path (Split-Path $exe.Trim()) "pythonw.exe"
                if (Test-Path $c) { return $c }
            }
        } catch { }
    }
    return $null
}

Write-Host ""
Write-Host "WorkBuddy 自动签到 · 一键安装" -ForegroundColor Cyan
Write-Host ("-" * 46) -ForegroundColor DarkGray

# --- 1. 定位 pythonw.exe ---
Write-Host "[1/3] 定位 pythonw.exe ..." -NoNewline
$pythonw = $ManualPythonw
# 必须先判空再 Test-Path：Test-Path "" 抛的是参数校验异常（不是返回 $false），
# 配合顶部的 $ErrorActionPreference = "Stop"，会让脚本直接死在这一行。
if (-not $pythonw -or -not (Test-Path $pythonw)) { $pythonw = Find-Pythonw }
if (-not $pythonw -or -not (Test-Path $pythonw)) {
    Write-Host " 失败" -ForegroundColor Red
    Write-Host ""
    Write-Host "没找到 pythonw.exe。请先安装 Python 3：https://www.python.org/downloads/" -ForegroundColor Yellow
    Write-Host "装好后重跑本脚本；或把脚本顶部的 `$ManualPythonw 填成完整路径。" -ForegroundColor Yellow
    exit 1
}
Write-Host " $pythonw" -ForegroundColor Green

# --- 2. 定位 signin.py ---
Write-Host "[2/3] 定位 signin.py ..." -NoNewline
$signin = $ManualSignin
# 同上：$ManualSignin 默认为空串，不判空会崩在 Test-Path 的参数校验上。
# $PSScriptRoot 在脚本被直接粘进控制台执行时也是空的，Join-Path 同样不接受空 Path。
if (-not $signin -or -not (Test-Path $signin)) {
    if ($PSScriptRoot) { $signin = Join-Path $PSScriptRoot "signin.py" }
}
if (-not $signin -or -not (Test-Path $signin)) { $signin = Join-Path (Get-Location) "signin.py" }
if (-not $signin -or -not (Test-Path $signin)) {
    Write-Host " 失败" -ForegroundColor Red
    Write-Host ""
    Write-Host "没找到 signin.py。请把本脚本和 signin.py 放在同一目录后重跑，" -ForegroundColor Yellow
    Write-Host "或把脚本顶部的 `$ManualSignin 填成完整路径。" -ForegroundColor Yellow
    exit 1
}
$signin = (Resolve-Path $signin).Path
Write-Host " $signin" -ForegroundColor Green

# --- 3. 创建本机续期任务 ---
Write-Host "[3/3] 创建定时任务 ..." -NoNewline
$root = Split-Path $signin
$sync = Join-Path $root "sync_credential.py"
try {
    $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive

    # 清理历史遗留的旧本地任务：日常任务由云端执行，本机只保留凭据续期
    foreach ($oldTask in @("WorkBuddyAutoSignin", "WorkBuddyGrowthPoll", "WorkBuddyKeepAlive")) {
        try { Unregister-ScheduledTask -TaskName $oldTask -Confirm:$false -ErrorAction SilentlyContinue } catch { }
    }

    if (-not (Test-Path $sync)) { throw "找不到 sync_credential.py：$sync，请完整克隆仓库后重试" }

    # 任务 1：凭据续期并推送云端 Secret（每天 09:30；开机错过会补跑）
    $act1 = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$sync`""
    $tri1 = New-ScheduledTaskTrigger -Daily -At "09:30"
    $set1 = New-ScheduledTaskSettingsSet -StartWhenAvailable -Hidden `
            -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries `
            -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
    Register-ScheduledTask -TaskName "WorkBuddyCredentialRenew" `
        -Action $act1 -Trigger $tri1 -Settings $set1 -Principal $principal `
        -Description "Export local WorkBuddy credential, verify, push GitHub Actions Secret" -Force | Out-Null
} catch {
    Write-Host " 失败" -ForegroundColor Red
    Write-Host ""
    Write-Host "错误信息：$($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
Write-Host " 完成" -ForegroundColor Green

# --- 收尾汇报 ---
Write-Host ""
Write-Host "本机续期任务已就位（日常签到/成长/新对话由 GitHub Actions 云端执行）：" -ForegroundColor Green
foreach ($row in @(
    @{ Name = "WorkBuddyCredentialRenew"; When = "每天 09:30"; What = "导出凭据并更新云端 Secret" }
)) {
    $t = Get-ScheduledTask -TaskName $row.Name
    $i = Get-ScheduledTaskInfo -TaskName $row.Name
    Write-Host ("  {0,-26} {1,-7} {2,-18} {3}" -f $row.Name, $t.State, $row.When, $row.What)
    Write-Host ("  {0,-26} 下次运行 {1}" -f "", $i.NextRunTime) -ForegroundColor DarkGray
}

Write-Host ""

# 识别云端仓库（owner/repo）：环境变量 → 当前仓库 origin 远端；识别不到就不显示链接。
# 结果同步写到本机配置，供无 .git 的部署目录中的续期脚本使用；代码里不写死账号/仓库。
function Get-RepoSlug {
    foreach ($key in @("WORKBUDDY_GITHUB_REPO", "GITHUB_REPOSITORY")) {
        $val = [Environment]::GetEnvironmentVariable($key)
        if ($val -and $val -match "^[^/\s]+/[^/\s]+$") { return $val }
    }
    try {
        $url = (& git -C $root config --get remote.origin.url 2>$null | Select-Object -First 1)
        if ($url -and $url.Trim() -match "github\.com[:/]([^/\s]+/[^/\s]+?)(\.git)?$") {
            return $Matches[1]
        }
    } catch { }
    try {
        $cfg = Join-Path $env:USERPROFILE ".workbuddy\auth\github-repo.txt"
        if (Test-Path $cfg) {
            $saved = (Get-Content -Path $cfg -ErrorAction SilentlyContinue | Select-Object -First 1)
            if ($saved -and $saved.Trim() -match "^[^/\s]+/[^/\s]+$") { return $saved.Trim() }
        }
    } catch { }
    return $null
}

$repoSlug = Get-RepoSlug
if ($repoSlug) {
    try {
        $repoCfg = Join-Path $env:USERPROFILE ".workbuddy\auth\github-repo.txt"
        $cfgDir = Split-Path $repoCfg
        if (-not (Test-Path $cfgDir)) { New-Item -ItemType Directory -Force -Path $cfgDir | Out-Null }
        Set-Content -Path $repoCfg -Value $repoSlug -Encoding ASCII
    } catch { }
}

$renewLog = Join-Path $env:USERPROFILE ".workbuddy\auth\renew.log"
Write-Host "续期日志：$renewLog" -ForegroundColor Cyan
if ($repoSlug) {
    Write-Host "云端运行记录：https://github.com/$repoSlug/actions" -ForegroundColor Cyan
} else {
    Write-Host "云端运行记录：打开你的 GitHub 仓库 → Actions 页面" -ForegroundColor Cyan
}
Write-Host ""
Write-Host "卸载本机任务：" -ForegroundColor DarkGray
Write-Host '  Unregister-ScheduledTask -TaskName "WorkBuddyCredentialRenew" -Confirm:$false' -ForegroundColor DarkGray
Write-Host ""
