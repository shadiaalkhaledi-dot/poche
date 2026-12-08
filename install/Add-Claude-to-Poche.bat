@echo off
setlocal
title Poche - add Claude (optional)
rem Optional AI layer: connects the Claude desktop app to Poche for AutoCAD (poche-autocad).
rem Read only: Claude never changes or saves a drawing. No administrator rights.
rem Installs, for this Windows user only: Python (if missing), the packages mcp + pywin32,
rem and the poche-autocad entry in Claude's settings (old settings kept as a .bak).
set "PS1=%~dp0Poche.extension\cad\connector\install_poche_connector.ps1"
if not exist "%PS1%" set "PS1=%~dp0..\cad\connector\install_poche_connector.ps1"
if not exist "%PS1%" (
  echo Could not find the Claude connector next to this file. Keep the Poche folder together.
  pause & exit /b 1
)
echo.
echo  This connects Claude to Poche for AutoCAD (optional, read only).
echo  Poche works fine without it.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%"
echo.
pause
