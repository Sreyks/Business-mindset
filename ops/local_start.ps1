# Поднимает всё, что нужно сайту на ноутбуке, и только то, что ещё не запущено: PostgreSQL (порт 5433) и сайт (порт 8093).
# Можно запускать сколько угодно раз — ничего не дублирует. Вызывается кнопкой и заданием планировщика (раз в 5 минут).
$root = Split-Path -Parent $PSScriptRoot
$pg = "C:\Program Files\PostgreSQL\18\bin"
$env:PYTHONIOENCODING = "utf-8"

if (-not (Get-NetTCPConnection -LocalPort 5433 -State Listen -ErrorAction SilentlyContinue)) {
    $ps = New-Object System.Diagnostics.ProcessStartInfo
    $ps.FileName = "$pg\pg_ctl.exe"
    $ps.Arguments = "-D `"$root\local\pgdata`" -o `"-p 5433 -c listen_addresses=127.0.0.1`" -l `"$root\local\pg.log`" start"
    $ps.CreateNoWindow = $true; $ps.UseShellExecute = $false
    [System.Diagnostics.Process]::Start($ps) | Out-Null
    Start-Sleep -Seconds 4
}
if (-not (Get-NetTCPConnection -LocalPort 8093 -State Listen -ErrorAction SilentlyContinue)) {
    Start-Process -FilePath "$root\.venv\Scripts\python.exe" -ArgumentList "ops\local_web.py" -WorkingDirectory $root `
        -RedirectStandardOutput "$root\local\web.log" -RedirectStandardError "$root\local\web.err" -WindowStyle Hidden
}
