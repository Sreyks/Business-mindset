# Создаёт задание Windows «ASVT Start»: раз в 5 минут проверяет, что база и сайт запущены, и поднимает их, если нет.
# Без прав администратора (через COM Schedule.Service, как C:\Claude\mechanic\create_tasks.ps1).
$ErrorActionPreference = "Stop"
$script = Join-Path $PSScriptRoot "local_start.ps1"
$imya = "ASVT Start ($env:USERNAME)"
$s = New-Object -ComObject Schedule.Service; $s.Connect(); $f = $s.GetFolder("\")
$z = $s.NewTask(0)
$z.RegistrationInfo.Description = "ASVT: PostgreSQL 5433 + site 8093 on this laptop"
$z.Principal.LogonType = 3; $z.Principal.RunLevel = 0
$z.Settings.Enabled = $true; $z.Settings.StartWhenAvailable = $true
$z.Settings.DisallowStartIfOnBatteries = $false; $z.Settings.StopIfGoingOnBatteries = $false
$z.Settings.ExecutionTimeLimit = "PT0S"; $z.Settings.MultipleInstances = 2
$t = $z.Triggers.Create(1)
$t.StartBoundary = (Get-Date).AddMinutes(1).ToString("yyyy-MM-ddTHH:mm:ss"); $t.Repetition.Interval = "PT5M"
$a = $z.Actions.Create(0)
$a.Path = "powershell.exe"
$a.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""
$f.RegisterTaskDefinition($imya, $z, 6, $null, $null, 3) | Out-Null
Write-Host "Готово: задание '$imya' создано (проверка каждые 5 минут)."
