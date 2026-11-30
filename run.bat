@echo off
title Intrycks SEO Dashboard
cd /d "%~dp0"

call pick_python.bat
if not defined PY set "PY=py"

echo Starting the dashboard. Your browser will open in a few seconds.
echo Keep this window open while you use the dashboard. Close it to stop.
echo.
%PY% -m streamlit run app.py
pause
