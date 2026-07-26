@echo off
setlocal
title Upload Agro Emergency Agent to GitHub
cd /d "%~dp0"

set "FULL_GIT=D:\Git\cmd\git.exe"
if not exist "%FULL_GIT%" (
  echo ERROR: Full Git installation was not found at D:\Git.
  pause
  exit /b 1
)

echo Connecting to GitHub...
"%FULL_GIT%" config --local credential.helper manager
"%FULL_GIT%" push -u origin main
if errorlevel 1 (
  echo.
  echo Upload failed. Complete the GitHub sign-in window and run this file again.
) else (
  echo.
  echo DONE: Project uploaded to the private GitHub repository.
)
pause
endlocal
