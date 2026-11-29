# Academic Performance and Early-Support Insights

A compact Data Engineering and Visualization Lab mini-project built with **Python, Flask, Pandas, Chart.js and PostgreSQL (Supabase)**.

The included 12-student CSV dataset is synthetic demonstration data. The local setup is designed to connect to the PostgreSQL database you already created in pgAdmin; do not create a second database if you already have one. Replace it with institution-approved or anonymized records before using real student information. Faculty review indicators are prompts for human review, not automatic student decisions.

## 1. What this project does

- Displays student count, average score, pass rate, attendance and faculty-review indicators.
- Visualizes subject performance, weekly attendance, marks distribution, learning activity and cohort comparison.
- Provides student **Create, Read, Update and Delete (CRUD)** operations.
- Provides attendance and assessment registers.
- Cleans and preprocesses CSV data using beginner-friendly Python and Pandas code.
- Uses **PostgreSQL for all application and ETL database operations**. Supabase is the recommended hosted PostgreSQL provider.
- Deploys as one Flask web service on Railway; the Flask app serves both website pages and APIs.

## 2. Requirements

- Python 3.10 or newer
- A running PostgreSQL Server (your existing pgAdmin-managed local database for development; Supabase for cloud deployment)
- Internet access only when installing dependencies or using a hosted PostgreSQL database
- VS Code (recommended)

Node.js is not required for this Flask + Chart.js version. The app uses one Flask server, so only one terminal is needed.

## 3. Connect your existing PostgreSQL database (pgAdmin)

You said you have already created the PostgreSQL database and executed its SQL query in pgAdmin. **Do not create a second database or rerun a destructive setup query.** pgAdmin is the client; the PostgreSQL Server service must be running.

1. In pgAdmin, note the existing database name, PostgreSQL username (often `postgres`), server host (usually `localhost`) and port (usually `5432`).
2. In the project root, copy `.env.example` to `.env` if `.env` does not already exist.
3. Set `DATABASE_URL` to point to the database you already created. Example only (replace the password and database name):

```env
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/YOUR_EXISTING_DATABASE
FLASK_SECRET_KEY=replace-with-a-long-random-secret
FLASK_DEBUG=0
COOKIE_SECURE=0
```

4. `database.py` tests the connection with `SELECT 1` and uses `CREATE TABLE IF NOT EXISTS` plus additive column checks. It does not drop your database or existing tables. The application expects the tables `students`, `subjects`, `assessments`, `attendance`, and `course_activity` with the columns in `sql/schema.sql`. If your existing query created those tables with different names or columns, compare it with `sql/schema.sql` before starting the ETL.
5. Never commit `.env`, paste the URL into screenshots, or share the database password. The application is PostgreSQL-only and will not silently switch to SQLite.

For later Railway deployment, replace only `DATABASE_URL` with the Supabase PostgreSQL URL in Railway Variables. Your local pgAdmin server is not reachable by Railway after deployment.

## 4. Windows 11 setup (one terminal)

1. Extract this ZIP to a folder such as `D:\Projects\academic_early_support_project`.
2. Open that folder in VS Code (**File → Open Folder**).
3. Select **Terminal → New Terminal**.
4. Run the setup file:

   ```powershell
   .\setup_windows.bat
   ```

5. On the first run, setup creates `.env` if it does not exist. Set `DATABASE_URL` to your existing pgAdmin PostgreSQL database, save `.env`, and run `setup_windows.bat` again.
6. Setup installs dependencies, tests your PostgreSQL connection and ensures any missing project tables exist. It asks whether you want to load the included synthetic starter CSVs. Choose `N` if your existing database already contains your own records; choose `Y` only when you want the starter data upserted.
7. Start the website:

   ```powershell
   .\run_windows.bat
   ```

8. Open:
   - Dashboard: <http://127.0.0.1:5000>
   - Health check: <http://127.0.0.1:5000/health>

The health endpoint must report `"status":"ok"` and a PostgreSQL label, such as `PostgreSQL (Local)`, `PostgreSQL (Supabase)` or `PostgreSQL (Railway)`. Keep the terminal open while using the website. Press `Ctrl+C` to stop it.

## 5. Student CRUD

Open **Student records** on the dashboard.

- **Create:** Add a student with a unique Student ID, cohort and program.
- **Read:** Search and view all student records.
- **Update:** Edit a student's details.
- **Delete:** Delete a student who has no linked academic records.

A student with linked marks, attendance or activity history cannot be hard-deleted because that would orphan academic records. Change the student's status to `Withdrawn` instead. The student table shows all records; it is not limited to the first 12 rows.

All CRUD changes are committed directly to the configured PostgreSQL database.

## 6. Basic ETL pipeline

The ETL folder contains one simple Python file for each stage:

| Stage | File | Purpose |
|---|---|---|
| Extract | `etl/extract.py` | Read source CSV files and check their columns |
| Clean | `etl/cleaning.py` | Trim text, standardize IDs, remove duplicates, handle missing values, convert numeric fields and validate marks/attendance |
| Preprocess | `etl/preprocessing.py` | Normalize scores and create analysis-ready summaries |
| Load | `etl/load_database.py` | Save cleaned records into PostgreSQL |
| Run all | `etl/run_pipeline.py` | Execute Extract → Clean → Preprocess → Load |

### Run the complete ETL

```powershell
.\.venv\Scripts\python.exe etl\run_pipeline.py
```

### Run one stage at a time

```powershell
.\.venv\Scripts\python.exe etl\extract.py
.\.venv\Scripts\python.exe etl\cleaning.py
.\.venv\Scripts\python.exe etl\preprocessing.py
.\.venv\Scripts\python.exe etl\load_database.py
```

The first three stages (extract, clean, preprocess) can run without database credentials. The load stage requires the PostgreSQL URL in `.env`.

### Beginner-friendly data cleaning example

The actual `etl/cleaning.py` script uses common Pandas operations:

```python
import pandas as pd

# 1. Read the original student CSV file
students = pd.read_csv("data/raw/students.csv")

# 2. Remove extra spaces and standardize student IDs
students["student_id"] = (
    students["student_id"].astype(str).str.strip().str.upper()
)

# 3. Remove rows where required student fields are missing
students = students.dropna(subset=["student_id", "cohort", "program"])

# 4. Remove duplicate student IDs (keep the first row)
students = students.drop_duplicates(subset=["student_id"])

# 5. Save cleaned data into a new CSV file
students.to_csv("data/processed/students_clean.csv", index=False)
```

The complete cleaner applies similarly simple steps to student, subject, assessment, attendance and course-activity CSVs. It checks score ranges and attendance denominators and flags rows that refer to unknown students or subjects. Read `etl/CLEANING_BASICS.md` for line-by-line explanations.

## 7. Replace the starter dataset with your CSVs

Place approved CSVs in `data/raw/` using these names:

- `students.csv`
- `subjects.csv`
- `assessments.csv`
- `attendance.csv`
- `course_activity.csv`
- `academic_calendar.csv` (optional)

Blank column-header examples are in `data/templates/`. Keep student IDs and subject IDs consistent across all files.

After replacing the source files, rebuild the PostgreSQL tables from the CSVs:

```powershell
.\.venv\Scripts\python.exe etl\run_pipeline.py --replace-db
```

The command asks you to type `REPLACE` before deleting existing academic rows. This can remove CRUD additions that are not present in the CSV files. Back up the database first.

## 8. Verify the PostgreSQL connection

Run:

```powershell
.\.venv\Scripts\python.exe database.py
```

Expected message:

```text
Checking PostgreSQL connection...
PostgreSQL connected; schema is ready.
```

The website `/health` endpoint also performs a live `SELECT 1` check. The database connection is PostgreSQL-only; there is no SQLite fallback.

## 9. Railway deployment

The project uses one Flask web service. The included `Procfile` runs Gunicorn and `railway.json` configures `/health` as the deployment health check.

1. Push the project to a private Git repository. Do not upload `.env`, real student CSVs, database dumps or credentials.
2. Create a Railway project and deploy the repository as one service.
3. In the Railway service **Variables**, set:
   - `DATABASE_URL` = your Supabase PostgreSQL connection URL
   - `FLASK_SECRET_KEY` = a new long random secret
   - `FLASK_DEBUG` = `0`
   - `COOKIE_SECURE` = `1`
4. Deploy. On startup the app checks PostgreSQL and creates any missing tables/indexes.
5. If the Supabase database is empty, run ETL once from your local machine using the same `DATABASE_URL`, or run the ETL as a one-off Railway command. Do not run `--replace-db` unless you intend to delete the existing academic rows first.
6. Generate a Railway public domain and open `/health`. It must report PostgreSQL and `status: ok`.

Use your existing local PostgreSQL database during development. For cloud deployment, use Supabase as the persistent PostgreSQL data store; Railway hosts the Flask app.

## 10. Project structure

```text
academic_early_support_project/
├── app.py                       # Flask website and REST API
├── database.py                  # PostgreSQL connection and schema setup
├── requirements.txt
├── setup_windows.bat            # Configure/check PostgreSQL, install, run ETL
├── run_windows.bat              # Check PostgreSQL and start website
├── etl/
│   ├── extract.py               # Step 1
│   ├── cleaning.py              # Step 2: basic Pandas cleaning
│   ├── CLEANING_BASICS.md       # Beginner explanation
│   ├── preprocessing.py         # Step 3
│   ├── load_database.py         # Step 4: PostgreSQL load
│   └── run_pipeline.py          # Run all stages
├── data/
│   ├── raw/                     # Input CSVs (synthetic starter data)
│   └── templates/               # Blank CSV templates
├── templates/                   # Flask HTML pages
├── static/                      # CSS and JavaScript
├── sql/schema.sql               # PostgreSQL schema
├── tests/                       # Automated tests
├── Procfile                     # Railway/Gunicorn start command
├── railway.json                 # Railway health check
├── PROJECT_REPORT.md
└── DEPLOYMENT_GUIDE.md
```

## 11. Metric definitions

- Normalized score = `score / max_score × 100`.
- Attendance rate = `sum(attended_sessions) / sum(scheduled_sessions) × 100`.
- Pass rate = share of valid assessment records at or above the subject pass mark.
- Review prompts use available score, attendance and engagement values. Missing data is not automatically treated as zero.

The default thresholds are teaching/demo values and should be validated before any real-world use.
