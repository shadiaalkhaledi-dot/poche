@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Poche - publish
REM ==========================================================================
REM  Publish-Poche.bat   (owner only; lives in Poche.extension\admin)
REM  One click:
REM    1. backs up your working Poche to GitHub (git commit + push)
REM    2. copies it into the shared OneDrive folder colleagues sync
REM  Never published: .git, admin, tests, docs, exchange, sources, caches.
REM  Families.panel is skipped too, until its first family has passed in Revit.
REM  The shared folder location is remembered in %APPDATA%\Poche\publish-path.txt
REM ==========================================================================

for %%I in ("%~dp0..") do set "EXT=%%~fI"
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
echo    Working copy : %EXT%
echo    Shared folder: %DEST%
echo.
if not exist "%EXT%\Poche.tab\" (
  echo    This file must sit in Poche.extension\admin. Can't find Poche.tab.
  pause & exit /b 1
)
set "NEWDEST="
set /p "NEWDEST=   Enter to use that shared folder, or paste another: "
if defined NEWDEST set "DEST=%NEWDEST:"=%"
>"%CFG%" echo %DEST%

REM ---- 1. GitHub backup -------------------------------------------------------
if not exist "%EXT%\.git\" (
  echo    [GitHub] skipped: this folder is not linked to GitHub yet.
  goto SHARE
)
set "MSG="
set /p "MSG=   What changed? (one line, Enter for 'Publish'): "
if not defined MSG set "MSG=Publish"
git -C "%EXT%" add -A
git -C "%EXT%" diff --cached --quiet
if errorlevel 1 (
  git -C "%EXT%" commit -q -m "%MSG%"
) else (
  echo    [GitHub] no new changes to save.
)
git -C "%EXT%" push -q
if errorlevel 1 (
  echo    [GitHub] push FAILED. Your work is saved locally; try Publish again later.
) else (
  echo    [GitHub] backed up.
)

:SHARE
REM ---- 2. shared folder ---------------------------------------------------------
if not exist "%DEST%\" mkdir "%DEST%"
robocopy "%EXT%" "%DEST%\Poche.extension" /MIR /XD .git __pycache__ admin tests docs install exchange sources Families.panel /XF *.pyc .gitignore /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
  echo    [Shared] copy FAILED. Is the shared folder open or read-only?
  pause & exit /b 1
)
copy /y "%EXT%\install\Add-Poche-to-Revit.bat" "%DEST%\Add-Poche-to-Revit.bat" >nul
copy /y "%EXT%\install\Add-Poche-to-AutoCAD.bat" "%DEST%\Add-Poche-to-AutoCAD.bat" >nul
copy /y "%EXT%\install\Add-Claude-to-Poche.bat" "%DEST%\Add-Claude-to-Poche.bat" >nul
copy /y "%EXT%\install\README-Poche.txt" "%DEST%\README-Poche.txt" >nul
>"%DEST%\Poche.extension\VERSION.txt" echo Published %DATE% %TIME%: %MSG%
echo    [Shared] published to %DEST%

echo.
echo    DONE. Colleagues get this version next time Revit starts (or on Reload).
echo    First time only: share %DEST% in OneDrive ^> People in DIALOG ^> Can view
echo.
pause
exit /b 0
