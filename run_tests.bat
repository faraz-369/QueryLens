@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\activate.bat" (
  echo Run setup_windows.bat first.
  pause
  exit /b 1
)
call ".venv\Scripts\activate.bat"
set SQLSENSE_TEST_MODE=1
set DATABASE_URL=sqlite:///./.tmp_sqlsense.db
pytest -q
pause
