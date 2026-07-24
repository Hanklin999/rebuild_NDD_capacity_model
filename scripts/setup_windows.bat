@echo off
setlocal
cd /d "%~dp0\.."
py -3.12 -m venv .venv
if errorlevel 1 py -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
if errorlevel 1 exit /b 1
echo.
echo Setup complete. Run scripts\run_streamlit_windows.bat
pause
