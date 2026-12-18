<#
.SYNOPSIS
  Đăng ký Windows Task Scheduler để tự động chạy scripts/sync_quota.py mỗi 30 phút (chạy ngầm, không hiện cửa sổ console).
#>
param(
    [int]$IntervalMinutes = 30,
    [string]$TaskName = "KindleDashboardQuotaSync"
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$ScriptPath = Join-Path $RepoRoot "scripts\sync_quota.py"
$LogPath = Join-Path $RepoRoot "scripts\sync_quota.log"

if (!(Test-Path $ScriptPath)) {
    throw "Không tìm thấy script: $ScriptPath"
}

$PythonCmd = Get-Command pythonw.exe -ErrorAction SilentlyContinue
if (!$PythonCmd) {
    $PythonCmd = Get-Command python.exe -ErrorAction SilentlyContinue
}
if (!$PythonCmd) {
    throw "Không tìm thấy python.exe hoặc pythonw.exe trong PATH."
}

$ExePath = $PythonCmd.Source
$WrapperCmd = "`"$ExePath`" `"$ScriptPath`" >> `"$LogPath`" 2>&1"

# Dùng conhost/powershell ẩn nếu không có pythonw để tránh bật cửa sổ cmd định kỳ
if ($ExePath -like "*pythonw.exe") {
    $Action = New-ScheduledTaskAction -Execute $ExePath -Argument "`"$ScriptPath`" --log-file `"$LogPath`"" -WorkingDirectory $RepoRoot
} else {
    $Action = New-ScheduledTaskAction `
        -Execute "powershell.exe" `
        -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -Command `"& '$ExePath' '$ScriptPath' *>> '$LogPath'`"" `
        -WorkingDirectory $RepoRoot
}

$StartAt = (Get-Date).AddMinutes(1)
$Trigger = New-ScheduledTaskTrigger -Once -At $StartAt -RepetitionInterval (New-TimeSpan -Minutes $IntervalMinutes)
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 2)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Tự động đồng bộ Antigravity Quota lên Kindle Dashboard mỗi $IntervalMinutes phút" `
    -Force | Out-Null

Write-Output "✅ Đã đăng ký Task Scheduler '$TaskName' (mỗi $IntervalMinutes phút)."
Write-Output "   Script : $ScriptPath"
Write-Output "   Python : $ExePath"
Write-Output "   Kiểm tra: Get-ScheduledTask -TaskName $TaskName"
