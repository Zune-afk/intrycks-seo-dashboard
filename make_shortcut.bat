@echo off
title Intrycks SEO app shortcut
cd /d "%~dp0"

set "PY=py"
where py >nul 2>nul || set "PY=python"

echo Putting the Intrycks SEO shortcut on your desktop and in the Start menu...
%PY% desktop_app.py --shortcut
echo.
echo Double-click Intrycks SEO to open the dashboard in its own window.
pause
