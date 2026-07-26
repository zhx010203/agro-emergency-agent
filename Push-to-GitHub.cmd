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
"%FULL_GIT%" -c safe.directory="%CD%" -c credential.helper=manager fetch origin main
if errorlevel 1 goto upload_error

echo Integrating existing repository files...
"%FULL_GIT%" -c safe.directory="%CD%" merge origin/main --allow-unrelated-histories -X ours --no-edit
if errorlevel 1 goto upload_error

echo Uploading project...
"%FULL_GIT%" -c safe.directory="%CD%" -c credential.helper=manager push -u origin main
if errorlevel 1 (
  goto upload_error
) else (
  echo.
  echo DONE: Project uploaded to the private GitHub repository.
  goto finished
)

:upload_error
(
  echo.
  echo Upload failed. Review the message above and run this file again.
)

:finished
pause
endlocal
