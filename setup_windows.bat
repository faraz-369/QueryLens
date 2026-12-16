@echo off
setlocal
cd /d "%~dp0"
echo ==========================================
echo QueryPilot - Windows setup
echo ==========================================
where py >nul 2>nul
if errorlevel 1 (
  echo Python Launcher not found. Install Python 3.11+ from https://www.python.org/downloads/ and enable the launcher.
  pause
  exit /b 1
)
py -3 --version
if errorlevel 1 (
  echo Python 3.11 or newer is required.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" py -3 -m venv .venv
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
if errorlevel 1 goto failed
pip install -e ".[dev]"
if errorlevel 1 goto failed
if not exist ".env" copy ".env.example" ".env" >nul
echo.
echo Setup complete. Double-click run_sqlsense.bat to start QueryPilot.
echo The default local mode uses deterministic fixtures and the bundled Chinook SQLite database.
pause
exit /b 0
:failed
echo Setup failed. Check the error above and your internet connection.
pause
exit /b 1
