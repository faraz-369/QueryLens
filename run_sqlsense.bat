@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\activate.bat" (
  echo Environment not found. Run setup_windows.bat first.
  pause
  exit /b 1
)
call ".venv\Scripts\activate.bat"
if not exist ".env" copy ".env.example" ".env" >nul
set DATABASE_URL=sqlite:///./.tmp_sqlsense.db
uvicorn sqlsense.api.main:app --host 127.0.0.1 --port 8000
echo QueryPilot stopped.
pause
