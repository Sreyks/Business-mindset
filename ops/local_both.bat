@echo off
rem Сайт и приложение РЯДОМ: слева обычное окно сайта, справа «телефон» с приложением. У каждого свой профиль браузера,
rem поэтому входить можно под разными логинами и сразу видеть, как одно и то же отражается в другом (например, заявку или покупку тарифа).
chcp 65001 >nul
cd /d "%~dp0.."
powershell -NoProfile -ExecutionPolicy Bypass -File ops\local_start.ps1
powershell -NoProfile -Command "for($i=0;$i -lt 40;$i++){ try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8093/api/health -TimeoutSec 2 | Out-Null; exit 0 } catch { Start-Sleep -Milliseconds 500 } }; exit 1"
set "UA=Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36"
set "EDGE=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if exist "%EDGE%" goto run_edge
set "EDGE=C:\Program Files\Google\Chrome\Application\chrome.exe"
if exist "%EDGE%" goto run_edge
start "" http://127.0.0.1:8093/
start "" http://127.0.0.1:8093/app
goto :eof
:run_edge
start "" "%EDGE%" "--app=http://127.0.0.1:8093/" "--user-data-dir=%~dp0..\local\site-profile" --window-position=0,0 --window-size=1000,880 --no-first-run
start "" "%EDGE%" "--app=http://127.0.0.1:8093/app" "--user-data-dir=%~dp0..\local\phone-profile" "--user-agent=%UA%" --touch-events=enabled --window-position=1020,0 --window-size=412,880 --no-first-run
goto :eof
