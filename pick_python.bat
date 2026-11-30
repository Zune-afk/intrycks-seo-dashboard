@echo off
rem Picks the Python the dashboard runs on and sets PY to it: 3.13, 3.12 or 3.11, the 64-bit (x64) kind.
rem Other Pythons (3.14 and up, 32-bit, ARM64) can't always install Streamlit's parts ready-made, so they're skipped.
rem An x64 Python on an ARM laptop is fine: Windows runs it, and it reports AMD64.
rem Leaves PY empty when this computer has none of them. Used by setup.bat, run.bat and make_shortcut.bat.
set "PY="
for %%V in (3.13 3.12 3.11) do (
  if not defined PY (
    py -%%V-64 -c "import platform, sys; sys.exit(platform.machine() != 'AMD64')" >nul 2>nul && set "PY=py -%%V-64"
  )
)
if not defined PY (
  python -c "import platform, sys; sys.exit(0 if (3, 11) <= sys.version_info[:2] <= (3, 13) and platform.machine() == 'AMD64' else 1)" >nul 2>nul && set "PY=python"
)
