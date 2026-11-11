@echo off
title Intrycks SEO team copy
cd /d "%~dp0"

set "PY=py"
where py >nul 2>nul || set "PY=python"

echo Making a copy of the dashboard for a teammate: the program only.
echo Your saved reports, clients, keyword lists and API details are left out.
echo.
%PY% tools\team_copy.py
echo.
echo Send them the zip on your desktop. It has a READ ME FIRST file with the steps.
echo.
pause
