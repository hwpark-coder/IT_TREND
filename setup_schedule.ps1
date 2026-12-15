# 매일 오전 9시에 run_daily.bat 을 실행하는 Windows 작업 스케줄러 작업을 등록합니다.
# 실행: PowerShell에서  .\setup_schedule.ps1   (시간을 바꾸려면 -At "08:30")
param([string]$At = "09:00")

$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$action = New-ScheduledTaskAction -Execute "$dir\run_daily.bat" -WorkingDirectory $dir
$trigger = New-ScheduledTaskTrigger -Daily -At $At
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1)
Register-ScheduledTask -TaskName "IT도서트렌드_매일수집" -Action $action -Trigger $trigger -Settings $settings -Force
Write-Host "등록 완료: 매일 $At 에 실행됩니다. (PC가 꺼져 있었다면 켜진 뒤 실행)"
