@echo off
rem AlloCalc from any directory: pythonw (no console window) with -I -S -B; without pythonw on PATH the py launcher
setlocal
set "ERRORLEVEL="
set "PY=pythonw"
where pythonw >nul 2>nul
if not "%errorlevel%"=="0" set "PY=pyw -3"
start "" %PY% -I -S -B "%~dp0AlloCalc.pyw" %*
