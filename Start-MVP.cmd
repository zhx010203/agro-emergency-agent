@echo off
setlocal
title Agro Emergency MVP
cd /d "%~dp0"
set "WRANGLER_LOG_PATH=.wrangler\wrangler.log"
if not defined AGRO_PYTHON set "AGRO_PYTHON=python"
where node.exe >nul 2>nul || goto node_error
where "%AGRO_PYTHON%" >nul 2>nul || if not exist "%AGRO_PYTHON%" goto python_error
if not exist "node_modules\.bin\vinext.CMD" goto app_error
if not exist "backend\algorithm_service.py" goto app_error
echo Starting Python SAR algorithm service...
start "SAR Algorithm Service" /min "%AGRO_PYTHON%" "%~dp0backend\algorithm_service.py"
echo Starting Agro Emergency web application...
echo The browser will open when both services are ready.
echo Keep this window open while using the MVP.
start "MVP Browser Launcher" /min powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$web='http://localhost:3000';$api='http://127.0.0.1:8765/health';for($i=0;$i -lt 120;$i++){try{$a=Invoke-WebRequest -UseBasicParsing -Uri $api -TimeoutSec 1;$w=Invoke-WebRequest -UseBasicParsing -Uri $web -TimeoutSec 1;if($a.StatusCode -eq 200 -and $w.StatusCode -ge 200){Start-Process $web;exit}}catch{};Start-Sleep -Seconds 1}"
call "node_modules\.bin\vinext.CMD" dev
goto stopped
:node_error
echo ERROR: Node.js was not found. Install Node.js 22.13 or newer.
pause
exit /b 1
:python_error
echo ERROR: Python was not found. Set AGRO_PYTHON to your Python executable.
pause
exit /b 1
:app_error
echo ERROR: MVP dependencies or algorithm service were not found.
pause
exit /b 1
:stopped
echo The MVP web service has stopped.
pause
endlocal
