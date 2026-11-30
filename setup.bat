@echo off
title Intrycks SEO Dashboard setup
cd /d "%~dp0"

call pick_python.bat
if not defined PY (
  echo.
  echo The dashboard needs Python 3.13, the 64-bit kind, and this computer doesn't have it.
  echo Newer Pythons like 3.14, 32-bit ones and ARM64 ones can't install some of its parts.
  echo On a laptop with an ARM processor such as Snapdragon, still choose the 64-bit installer, not ARM64.
  echo.
  echo Pythons on this computer now:
  py --list 2>nul || python --version 2>nul || echo   none found
  echo.
  echo 1. Open python.org, Downloads, Windows, and pick the newest Python 3.13 release.
  echo 2. Download "Windows installer (64-bit)" and run it.
  echo 3. On the first screen tick "Add python.exe to PATH", then press Install Now.
  echo 4. Double-click setup.bat again. Other Pythons can stay installed.
  echo.
  pause
  exit /b 1
)
echo Using Python:
%PY% --version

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
