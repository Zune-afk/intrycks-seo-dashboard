@echo off
title Intrycks SEO Dashboard setup
cd /d "%~dp0"

set "PY=py"
where py >nul 2>nul || set "PY=python"

%PY% --version >nul 2>nul
if errorlevel 1 (
  echo.
  echo Python was not found on this computer.
  echo Install it from python.org first, and tick "Add python.exe to PATH" on the first installer screen.
  echo Then double-click setup.bat again.
  echo.
  pause
  exit /b 1
)

echo Installing what the dashboard needs. The first time this takes a few minutes...
echo.
%PY% -m pip install --upgrade pip
%PY% -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Something went wrong during the install.
  echo Copy the messages above and send them to Claude.
  echo.
  pause
  exit /b 1
)

echo.
echo All set. Now double-click run.bat to open the dashboard.
echo.
pause
