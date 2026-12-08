@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Poche - add to Revit
REM ==========================================================================
REM  Add-Poche-to-Revit.bat
REM  Adds the Poche folder this file sits in to pyRevit's extension folders
REM  for the current Windows user, the same way the DIALOG DT Crash Kit does.
REM  Needs pyRevit already installed. No admin rights. Run once per user.
REM  Updates arrive by themselves when this shared folder syncs: just Reload.
REM ==========================================================================

for %%I in ("%~dp0.") do set "EXT_PARENT=%%~fI"
echo.
echo  ==============================================================
echo    POCHE - add to pyRevit
echo  ==============================================================
echo.
if not exist "%EXT_PARENT%\Poche.extension\" (
  echo    Can't find Poche.extension in this folder.
  echo    Keep the Poche folder together, then run this again.
  echo.
  pause
  exit /b 1
)
echo    Folder to add:
echo      %EXT_PARENT%
echo.

call :FindCli
if not defined PYCLI goto MANUAL

set "PKP=%TEMP%\poche_pyrevit_paths.txt"
"%PYCLI%" extensions paths > "%PKP%" 2>nul
findstr /i /x /l /c:"%EXT_PARENT%" "%PKP%" >nul 2>&1
if not errorlevel 1 goto ALREADY
REM  Two copies of Poche.extension confuse pyRevit. Forget older Poche folders.
set "FORGOT=0"
for /f "usebackq delims=" %%P in ("%PKP%") do call :ForgetOld "%%P"
"%PYCLI%" extensions paths add "%EXT_PARENT%"
if errorlevel 1 goto MANUAL
"%PYCLI%" extensions paths > "%PKP%" 2>nul
findstr /i /x /l /c:"%EXT_PARENT%" "%PKP%" >nul 2>&1
if errorlevel 1 goto MANUAL
del "%PKP%" >nul 2>&1
echo    DONE. Poche is added for %USERNAME%.
if not "%FORGOT%"=="0" echo    Removed %FORGOT% older Poche folder(s) from pyRevit.
goto RELOAD

:ALREADY
del "%PKP%" >nul 2>&1
echo    Poche is already set up for %USERNAME%. Nothing to do here.

:RELOAD
REM  Poche for AutoCAD comes with it (Revit also keeps it updated at every start).
set "ACADSRC=%EXT_PARENT%\Poche.extension\cad\Poche.bundle"
set "ACADDEST=%APPDATA%\Autodesk\ApplicationPlugins\Poche.bundle"
set "HASACAD="
for /d %%D in ("%APPDATA%\Autodesk\AutoCAD*") do set "HASACAD=1"
if exist "%ACADSRC%\PackageContents.xml" if defined HASACAD (
  robocopy "%ACADSRC%" "%ACADDEST%" /E /NFL /NDL /NJH /NJS /NP >nul
  echo    Poche for AutoCAD is installed too: a Poche tab appears next time AutoCAD starts.
)
echo.
echo  --------------------------------------------------------------
echo    Close this window. Then in Revit:
echo      pyRevit tab ^> Reload  (or start Revit)
echo    The Poche tab appears.
echo.
echo    Keep this folder where it is: pyRevit loads Poche from
echo      %EXT_PARENT%
echo    Updates arrive when this folder syncs. Just Reload.
echo  --------------------------------------------------------------
echo.
pause
exit /b 0

:MANUAL
<nul set /p "=%EXT_PARENT%" | clip
echo    The pyRevit command line tool was not found, so add it by hand.
echo    The folder path is already copied - paste it with Ctrl+V.
echo.
echo      1. Revit ^> pyRevit tab ^> Settings.
echo      2. Custom Extension Directories ^> Add folder ^> paste:
echo           %EXT_PARENT%
echo      3. Save Settings and Reload.
echo.
echo    No pyRevit tab in Revit? pyRevit isn't installed. Ask DT.
echo.
pause
exit /b 2

:FindCli
set "PYCLI="
for /f "delims=" %%P in ('where pyrevit 2^>nul') do if not defined PYCLI set "PYCLI=%%P"
if defined PYCLI goto :eof
for %%P in ("%APPDATA%\pyRevit-Master\bin\pyrevit.exe" "%ProgramData%\pyRevit-Master\bin\pyrevit.exe" "%ProgramFiles%\pyRevit CLI\pyrevit.exe") do if not defined PYCLI if exist "%%~P" set "PYCLI=%%~P"
goto :eof

:ForgetOld
REM  %1 = one registered folder. Forget it when it is another Poche copy:
REM  a folder that holds Poche.extension, or the old development name.
set "OP=%~1"
if /i "%OP%"=="%EXT_PARENT%" goto :eof
if exist "%OP%\Poche.extension\" goto ForgetIt
if /i "%OP:~-13%"=="\Claude\Datum" goto ForgetIt
goto :eof
:ForgetIt
"%PYCLI%" extensions paths forget "%OP%" >nul 2>&1
if errorlevel 1 goto :eof
set /a FORGOT+=1
echo    Removed older copy: %OP%
goto :eof
