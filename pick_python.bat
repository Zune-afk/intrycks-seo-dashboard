@echo off
rem Picks the Python the dashboard runs on and sets PY to it: 3.13, 3.12 or 3.11, the 64-bit kind.
rem Newer Pythons (3.14 and up) and 32-bit ones can't install Streamlit's parts ready-made, so they're skipped.
rem Leaves PY empty when this computer has none of them. Used by setup.bat, run.bat and make_shortcut.bat.
set "PY="
for %%V in (3.13 3.12 3.11) do (
  if not defined PY (
    py -%%V-64 -c "import sys" >nul 2>nul && set "PY=py -%%V-64"
  )
)
if not defined PY (
  python -c "import sys, struct; sys.exit(0 if (3, 11) <= sys.version_info[:2] <= (3, 13) and struct.calcsize('P') == 8 else 1)" >nul 2>nul && set "PY=python"
)
