@echo off
chcp 65001 >nul
cd /d "%~dp0"

where pythonw >nul 2>nul
if errorlevel 1 goto trypython

start "" pythonw "%~dp0image_editor.py"
exit /b

:trypython
where python >nul 2>nul
if errorlevel 1 goto nopython

python "%~dp0image_editor.py"
exit /b

:nopython
echo.
echo Python was not found. Please install Python 3.8 or newer:
echo   https://www.python.org/downloads/
echo During installation, check "Add Python to PATH".
echo.
pause