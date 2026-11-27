@echo off
rem «Эмулятор телефона»: приложение АСВТ в узком окне размером с телефон, с сенсорным вводом и «телефонным» User-Agent.
rem Так можно потыкать мобильную версию (таблетка-меню, заставка, вход) прямо на компьютере. Настоящий Android-эмулятор не нужен.
chcp 65001 >nul
cd /d "%~dp0.."
powershell -NoProfile -ExecutionPolicy Bypass -File ops\local_start.ps1
powershell -NoProfile -Command "for($i=0;$i -lt 40;$i++){ try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8093/api/health -TimeoutSec 2 | Out-Null; exit 0 } catch { Start-Sleep -Milliseconds 500 } }; exit 1"
set "URL=http://127.0.0.1:8093/app"
set "PROFILE=%~dp0..\local\phone-profile"
set "UA=Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36"
set "EDGE=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if exist "%EDGE%" goto run_edge
set "EDGE=C:\Program Files\Google\Chrome\Application\chrome.exe"
if exist "%EDGE%" goto run_edge
start "" %URL%
goto :eof
:run_edge
start "" "%EDGE%" "--app=%URL%" "--user-data-dir=%PROFILE%" "--user-agent=%UA%" --touch-events=enabled --window-size=412,880 --no-first-run
goto :eof
