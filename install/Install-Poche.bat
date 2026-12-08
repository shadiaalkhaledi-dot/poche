@echo off
setlocal EnableExtensions
title Poche - install or update
REM ==========================================================================
REM  Install-Poche.bat
REM  Installs Poche into pyRevit from GitHub for the current Windows user, or
REM  updates it if it is already installed. No admin rights.
REM  The repository is private: you need the read token you were given.
REM  The token is passed to pyRevit only. It is never written to this file.
REM ==========================================================================
set "REPO=https://github.com/shadiaalkhaledi-dot/poche.git"
set "NAME=Poche"

echo.
echo   POCHE  -  install or update
echo   --------------------------------------------------------------

set "PYCLI="
for /f "delims=" %%P in ('where pyrevit 2^>nul') do if not defined PYCLI set "PYCLI=%%P"
for %%P in ("%APPDATA%\pyRevit-Master\bin\pyrevit.exe" "%ProgramData%\pyRevit-Master\bin\pyrevit.exe" "%ProgramFiles%\pyRevit CLI\pyrevit.exe") do if not defined PYCLI if exist "%%~P" set "PYCLI=%%~P"
if not defined PYCLI (
  echo   pyRevit is not installed on this computer, or its command-line
  echo   tool was not found. Install pyRevit first.
  pause & exit /b 1
)

"%PYCLI%" extensions | findstr /i /c:"%NAME%" >nul 2>&1
if not errorlevel 1 goto UPDATE

echo   Paste the Poche read token you were given, then press Enter.
echo   (It is shown while you type; nobody else sees this window.)
set /p "TOKEN=  Token: "
if not defined TOKEN ( echo   No token entered. & pause & exit /b 1 )
"%PYCLI%" extend ui %NAME% "%REPO%" --token=%TOKEN% --persist-credentials
set "TOKEN="
if errorlevel 1 (
  echo.
  echo   Install failed. Check the token is correct and not expired.
  pause & exit /b 1
)
echo.
echo   DONE. Poche is installed.
goto RELOAD

:UPDATE
echo   Poche is already installed. Updating to the latest version...
"%PYCLI%" extensions update %NAME%
if errorlevel 1 ( echo   Update failed. & pause & exit /b 1 )
echo   DONE. Poche is up to date.

:RELOAD
echo.
echo   In Revit: pyRevit tab ^> Reload (or start Revit).
echo   Later updates: Poche tab ^> Help ^> Update, or run this file again.
echo.
pause
exit /b 0
