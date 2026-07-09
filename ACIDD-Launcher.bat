@echo off
setlocal
title ACIDD Launcher
cd /d "%~dp0"

:menu
cls
echo ============================================================================
echo                              ACIDD Launcher
echo              Arbitrary Cuts In Diffraction Data - v1.0.0
echo ============================================================================
echo.
echo    [1] Run ACIDD
echo    [2] Update / repair ACIDD
echo    [3] Open ACIDD folder
echo    [4] Open ACIDD shell
echo    [5] Exit
echo.
choice /C 12345 /M "Select option"
if errorlevel 5 goto end
if errorlevel 4 goto shell
if errorlevel 3 goto folder
if errorlevel 2 goto update
if errorlevel 1 goto run
goto menu

:run
call "%~dp0run-acidd.bat"
goto menu

:update
call "%~dp0update-acidd.bat"
goto menu

:folder
explorer "%~dp0."
goto menu

:shell
cmd /k call "%~dp0.venv\Scripts\activate.bat"
goto menu

:end
endlocal
