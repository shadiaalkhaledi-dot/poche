@echo off
setlocal
rem Poché for AutoCAD: copies Poche.bundle into your AutoCAD plug-ins folder. No administrator rights.
rem Run it from the shared Poché folder. Run it again any time to update.
set "SRC=%~dp0..\cad\Poche.bundle"
if not exist "%SRC%\PackageContents.xml" set "SRC=%~dp0cad\Poche.bundle"
if not exist "%SRC%\PackageContents.xml" set "SRC=%~dp0Poche.extension\cad\Poche.bundle"
set "DEST=%APPDATA%\Autodesk\ApplicationPlugins\Poche.bundle"
if not exist "%SRC%\PackageContents.xml" (
  echo Could not find Poche.bundle next to this file.
  pause & exit /b 1
)
tasklist /FI "IMAGENAME eq acad.exe" 2>nul | find /I "acad.exe" >nul && (
  echo Please close AutoCAD first, then run this again.
  pause & exit /b 1
)
robocopy "%SRC%" "%DEST%" /MIR /NFL /NDL /NJH /NJS /NP >nul
if %ERRORLEVEL% GEQ 8 (
  echo Copy failed.
  pause & exit /b 1
)
echo.
echo  Poche for AutoCAD is installed.
echo  Start AutoCAD: a "Poche" ribbon tab appears. Type POCHEHELP for the commands.
echo  No tab? Right-click the ribbon ^> Show Tabs ^> tick Poche.
echo.
pause
