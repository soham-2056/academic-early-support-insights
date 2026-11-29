@echo off
setlocal
cd /d "%~dp0"
echo ================================================
echo Academic Insights - Windows 11 setup (PostgreSQL)
echo ================================================
python --version
if errorlevel 1 (
  echo ERROR: Python was not found. Install Python 3.10 or later.
  pause
  exit /b 1
)
if not exist .venv\Scripts\python.exe python -m venv .venv
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install --upgrade pip
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
if not exist .env (
  copy .env.example .env >nul
  echo.
  echo A new .env file was created.
  echo Open .env and set DATABASE_URL to your existing local PostgreSQL database URL.
  echo Save .env, then run setup_windows.bat again.
  pause
  exit /b 2
)
.venv\Scripts\python.exe -c "from dotenv import dotenv_values; import sys; u=(dotenv_values('.env').get('DATABASE_URL') or '').strip(); ok=u.startswith(('postgres://','postgresql://','postgresql+psycopg2://')) and 'YOUR_PASSWORD' not in u and 'YOUR_EXISTING_DATABASE' not in u; print('PostgreSQL URL: '+('configured' if ok else 'MISSING or still contains example placeholders')); sys.exit(0 if ok else 1)"
if errorlevel 1 goto database_config
if not exist data\raw\students.csv goto missingdata
if not exist data\raw\subjects.csv goto missingdata
if not exist data\raw\assessments.csv goto missingdata
if not exist data\raw\attendance.csv goto missingdata
if not exist data\raw\course_activity.csv goto missingdata
echo.
echo Checking the existing PostgreSQL database and ensuring required tables exist...
.venv\Scripts\python.exe database.py
if errorlevel 1 goto fail
echo.
echo Database setup is complete. Existing tables and rows have not been dropped.
echo The starter CSVs contain synthetic demo data and will upsert matching IDs.
set /p LOADSTARTER=Load or update starter CSV data into this PostgreSQL database now? (Y/N):
if /I "%LOADSTARTER%"=="Y" (
  echo Running ETL and loading the cleaned data into PostgreSQL...
  .venv\Scripts\python.exe etl\run_pipeline.py
  if errorlevel 1 goto fail
) else (
  echo Skipping ETL data load. You can run etl\run_pipeline.py later when ready.
)
echo.
echo Setup complete. Start the website with run_windows.bat.
echo This project uses ONE Flask server and your existing PostgreSQL database.
pause
exit /b 0
:database_config
echo.
echo ERROR: PostgreSQL DATABASE_URL is missing or invalid.
echo Open .env and set DATABASE_URL to your existing local or hosted PostgreSQL connection URL,
echo save the file, and run setup_windows.bat again.
pause
exit /b 1
:missingdata
echo ERROR: One or more required CSV source files are missing from data\raw.
echo Restore the approved source CSV files before running ETL.
pause
exit /b 1
:fail
echo Setup failed. Read the error above, then check README.md and DEPLOYMENT_GUIDE.md.
pause
exit /b 1
