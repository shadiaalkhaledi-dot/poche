@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Poche - publish to the shared folder
REM ==========================================================================
REM  Publish-Poche.bat   (owner only)
REM  Copies your working Poche (the folder above this one) into the shared
REM  folder colleagues sync. They get it on their next pyRevit Reload.
REM  Never copies: exchange (model data), sources, .git, __pycache__.
REM  The shared folder location is remembered in %APPDATA%\Poche\publish-path.txt
REM ==========================================================================

for %%I in ("%~dp0..") do set "SRC=%%~fI"
set "CFG=%APPDATA%\Poche\publish-path.txt"
if not exist "%APPDATA%\Poche\" mkdir "%APPDATA%\Poche"

set "DEST="
if exist "%CFG%" set /p DEST=<"%CFG%"
if not defined DEST if defined OneDriveCommercial set "DEST=%OneDriveCommercial%\Poche"
if not defined DEST set "DEST=%USERPROFILE%\Poche-shared"

echo.
echo  ==============================================================
echo    POCHE - publish
echo  ==============================================================
echo    From : %SRC%\Poche.extension
echo    To   : %DEST%
echo.
set "NEWDEST="
set /p "NEWDEST=   Press Enter to publish there, or paste another folder: "
if defined NEWDEST set "DEST=%NEWDEST:"=%"

if not exist "%SRC%\Poche.extension\" (
  echo    Can't find Poche.extension in %SRC%.
  pause & exit /b 1
)
if not exist "%DEST%\" mkdir "%DEST%"
>"%CFG%" echo %DEST%

robocopy "%SRC%\Poche.extension" "%DEST%\Poche.extension" /MIR /XD .git __pycache__ exchange sources /XF *.pyc /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
  echo    Copy failed. Is the shared folder open or read-only?
  pause & exit /b 1
)
copy /y "%SRC%\Add-Poche-to-Revit.bat" "%DEST%\Add-Poche-to-Revit.bat" >nul
copy /y "%SRC%\README-Poche.txt" "%DEST%\README-Poche.txt" >nul 2>&1
>"%DEST%\Poche.extension\VERSION.txt" echo Published %DATE% %TIME% by %USERNAME%

echo.
echo    DONE. Published to %DEST%
echo.
echo    First time only: share that folder in OneDrive
echo      right-click ^> Share ^> People in DIALOG ^> Can view
echo    Colleagues: Add shortcut to My files, then run Add-Poche-to-Revit.bat.
echo    Everyone else just Reloads to get this version.
echo.
pause
exit /b 0
