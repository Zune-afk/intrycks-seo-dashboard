@echo off
title Intrycks SEO app shortcut
cd /d "%~dp0"

call pick_python.bat
if not defined PY set "PY=py"

echo Putting the Intrycks SEO shortcut on your desktop and in the Start menu...
%PY% desktop_app.py --shortcut
echo.
echo Double-click Intrycks SEO to open the dashboard in its own window.
pause
