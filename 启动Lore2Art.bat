@echo off
setlocal
cd /d "%~dp0"
title Lore2Art UI - Close this window to stop
powershell -NoProfile -Command "try { $r=Invoke-WebRequest -Uri 'http://127.0.0.1:8765/' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200 -and $r.Content.Contains('Lore2Art')) { exit 0 } } catch {}; exit 1"
if not errorlevel 1 (
  start "" "http://127.0.0.1:8765/"
  echo Lore2Art is already running. Use the stop launcher to stop it.
  pause
  exit /b 0
)
where python >nul 2>nul
if errorlevel 1 (
  py -3 "%~dp0skills\lore2art\start-ui.py" --data-dir "%~dp0.lore2art"
) else (
  python "%~dp0skills\lore2art\start-ui.py" --data-dir "%~dp0.lore2art"
)
if errorlevel 1 pause
