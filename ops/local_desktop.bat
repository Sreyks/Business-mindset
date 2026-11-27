@echo off
rem Десктоп-версия приложения АСВТ: поднимает базу и сайт (если ещё не запущены) и открывает приложение в ОТДЕЛЬНОМ ОКНЕ
rem без адресной строки и вкладок — как программу. Ничего скачивать не нужно: окно даёт Edge/Chrome (режим --app).
rem Настоящий упакованный вариант на Electron — папка desktop\ (см. desktop\README.md).
chcp 65001 >nul
cd /d "%~dp0.."
powershell -NoProfile -ExecutionPolicy Bypass -File ops\local_start.ps1
powershell -NoProfile -Command "for($i=0;$i -lt 40;$i++){ try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8093/api/health -TimeoutSec 2 | Out-Null; exit 0 } catch { Start-Sleep -Milliseconds 500 } }; exit 1"
set "URL=http://127.0.0.1:8093/app"
rem отдельная папка профиля: у приложения свои вход и настройки, обычный браузер не трогаем
set "PROFILE=%~dp0..\local\desktop-profile"
set "EDGE=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if exist "%EDGE%" goto run_edge
set "EDGE=C:\Program Files\Microsoft\Edge\Application\msedge.exe"
if exist "%EDGE%" goto run_edge
set "CHROME=C:\Program Files\Google\Chrome\Application\chrome.exe"
if exist "%CHROME%" goto run_chrome
start "" %URL%
goto :eof
:run_edge
start "" "%EDGE%" "--app=%URL%" --user-data-dir="%PROFILE%" --window-size=1100,780 --no-first-run
goto :eof
:run_chrome
start "" "%CHROME%" "--app=%URL%" --user-data-dir="%PROFILE%" --window-size=1100,780 --no-first-run
goto :eof
