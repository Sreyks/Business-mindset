@echo off
chcp 65001 >nul
cd /d "%~dp0.."
powershell -NoProfile -ExecutionPolicy Bypass -File ops\local_start.ps1
timeout /t 5 >nul
start "" http://localhost:8093/?stay
