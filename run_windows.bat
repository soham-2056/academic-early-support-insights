@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Run setup_windows.bat first.
  pause
  exit /b 1
)
if not exist .env (
  echo .env is missing. Run setup_windows.bat and configure DATABASE_URL first.
  pause
  exit /b 1
)
echo Checking PostgreSQL connection...
.venv\Scripts\python.exe -c "from database import check_database_connection; check_database_connection(); print('PostgreSQL connection OK')"
if errorlevel 1 (
  echo.
  echo PostgreSQL connection failed. Check DATABASE_URL, PostgreSQL Server status, host, port, database name and password in .env.
  pause
  exit /b 1
)
.venv\Scripts\python.exe app.py
pause
