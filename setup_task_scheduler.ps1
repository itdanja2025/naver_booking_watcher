param(
    [int]$IntervalMinutes = 5,
    [string]$TaskName = "NaverBookingWatcher"
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PyScript = Join-Path $ScriptDir "check_booking.py"
$ConfigFile = Join-Path $ScriptDir "config.json"

if (-not (Test-Path $ConfigFile)) {
    Write-Host "먼저 config.example.json을 config.json으로 복사하고 ntfy_topic을 입력하세요." -ForegroundColor Yellow
    exit 1
}

$PythonCmd = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $PythonCmd) {
    Write-Host "python 실행 파일을 찾을 수 없습니다." -ForegroundColor Red
    exit 1
}

$PythonwCmd = $PythonCmd -replace 'python\.exe$', 'pythonw.exe'
$ExePath = if (Test-Path $PythonwCmd) { $PythonwCmd } else { $PythonCmd }

$Action = New-ScheduledTaskAction -Execute $ExePath -Argument "`"$PyScript`"" -WorkingDirectory $ScriptDir
$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes $IntervalMinutes) -RepetitionDuration (New-TimeSpan -Days 3650)
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 2)

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null

Write-Host "작업 스케줄러 등록 완료!" -ForegroundColor Green
Write-Host "작업 이름 : $TaskName"
Write-Host "실행 주기 : ${IntervalMinutes}분마다 (백그라운드 숨김 실행)"
Write-Host "중지/삭제 : Unregister-ScheduledTask -TaskName '$TaskName' -Confirm:`$false"
