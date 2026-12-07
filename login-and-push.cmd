@echo off
REM Double-click or run from cmd: login via GitHub URL in browser, then push.
cd /d "%~dp0"
where gh >nul 2>&1
if errorlevel 1 (
  echo Install GitHub CLI first:  winget install --id GitHub.cli
  echo Then reopen this window and run login-and-push.cmd again.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0push-to-github.ps1"
if errorlevel 1 pause
pause
