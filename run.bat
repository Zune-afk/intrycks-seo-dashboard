@echo off
title Intrycks SEO Dashboard
cd /d "%~dp0"

set "PY=py"
where py >nul 2>nul || set "PY=python"

echo Starting the dashboard. Your browser will open in a few seconds.
echo Keep this window open while you use the dashboard. Close it to stop.
echo.
%PY% -m streamlit run app.py
pause
