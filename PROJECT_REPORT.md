# Mini Project Report

## Academic Performance and Early-Support Insights

**Lab:** Data Engineering and Visualization Lab  
**Application:** Flask + Chart.js  
**Data processing:** Python, Pandas and NumPy  
**Database:** PostgreSQL (Supabase) for local development and deployment  
**Deployment:** Railway + Gunicorn

> The included 12-student dataset is synthetic demonstration data. Replace it with approved, anonymized institutional data before using the project with real student information.

## 1. Abstract

This mini project demonstrates an end-to-end academic analytics workflow. Source files describing student profiles, subjects, assessment scores, attendance and course activity are extracted from CSV files, cleaned and validated, transformed into analysis-ready tables, and loaded into a relational database. A web dashboard summarizes student performance, attendance, pass rates and learning engagement. Faculty-facing review indicators are transparent prompts for human follow-up, not automated student classifications.

## 2. Problem statement

Academic data is often stored in separate spreadsheets. Inconsistent IDs, duplicate entries, missing marks, different maximum assessment scores and invalid attendance denominators make it difficult to create reliable comparisons. This project demonstrates how a repeatable ETL pipeline and relational data model can combine the information for visual analysis.

## 3. Objectives

1. Extract academic data from simple CSV source files.
2. Clean duplicate IDs, inconsistent text, missing fields and invalid scores or attendance values.
3. Normalize assessment marks to a common 0–100 scale.
4. Aggregate performance by student, subject and cohort.
5. Create a dashboard with meaningful visualizations.
6. Implement student create, read, update and delete operations.
7. Store all application and ETL data in PostgreSQL hosted by Supabase.
8. Deploy the Flask application through Railway.

## 4. Technology stack

| Layer | Technology | Role |
|---|---|---|
| Web application | Flask | Serves pages and JSON APIs |
| Frontend | HTML, CSS, JavaScript | Dashboard and forms |
| Charts | Chart.js | Interactive bar, line and doughnut charts |
| ETL | Python, Pandas, NumPy | Extract, clean, transform and validate data |
| Database access | SQLAlchemy | PostgreSQL connection and queries |
| Database | PostgreSQL | Supabase-hosted relational database for all environments |
| Hosting | Supabase PostgreSQL | Persistent hosted relational database |
| Deployment | Railway + Gunicorn | Optional hosted Flask service |

## 5. Dataset and relational model

The starter project contains 12 synthetic student profiles, 6 subjects and linked assessment, attendance and course-activity records. Replace these files with the institution-approved dataset before using the project for a real cohort.

The relational schema contains five main tables:

- `students`: student ID, name, cohort, program and enrollment status.
- `subjects`: subject ID, subject name, pass mark and term.
- `assessments`: assessment event, student, subject, type, score, maximum score, date and validity flag.
- `attendance`: student, subject, week/date, scheduled sessions, attended sessions and validity flag.
- `course_activity`: student, subject, resources viewed, assignments submitted, discussion posts and validity flag.

Foreign keys link assessment, attendance and course-activity rows to students and subjects. This preserves referential integrity and prevents accidental deletion of students with linked academic history.

## 6. ETL methodology

The pipeline is split into five beginner-friendly files under `etl/`:

| Stage | Script | Main work |
|---|---|---|
| Extract | `etl/extract.py` | Read source CSVs and validate required columns |
| Clean | `etl/cleaning.py` | Trim text, standardize IDs, remove missing/duplicate rows, convert numeric fields and validate ranges |
| Preprocess | `etl/preprocessing.py` | Normalize scores and calculate student/subject/attendance/activity summaries |
| Load | `etl/load_database.py` | Load cleaned records into PostgreSQL |
| Run all | `etl/run_pipeline.py` | Execute the complete Extract → Clean → Preprocess → Load workflow |

The cleaning script demonstrates basic Pandas operations including `read_csv()`, `str.strip()`, `str.upper()`, `dropna()`, `drop_duplicates()`, `to_numeric()` and `to_csv()`.

### Data validation rules

- Student and subject IDs are trimmed and uppercased.
- Duplicate keys are removed, keeping the first record.
- Assessment scores must be numeric, non-negative, and no greater than a positive maximum score.
- Score normalization is `score / max_score * 100`.
- Attendance must have positive scheduled sessions and attended sessions between zero and scheduled sessions.
- Foreign keys in assessment, attendance and activity files must reference known students and subjects.
- Invalid fact rows are flagged and excluded from dashboard metrics.
- Missing indicators are not automatically converted to zero for faculty review calculations.

## 7. Dashboard and visualizations

The dashboard presents:

1. Total student profiles and active-student count.
2. Average normalized assessment score.
3. Weighted attendance percentage.
4. Pass rate against each subject's pass mark.
5. Number of records with faculty-review prompts.
6. Subject comparison chart for average score and pass rate.
7. Weekly attendance trend line.
8. Assessment score distribution by 10-point bands.
9. Engagement breakdown for resources, assignments and discussion posts.
10. Cohort performance comparison.

Review prompts use configurable instructional thresholds: attendance below 75%, available average marks below 40%, or low recorded activity. They are intended to support human review only and must not be used as a sole basis for consequential academic decisions.

## 8. CRUD functionality

The Student records screen supports:

- **Create:** Add a student profile with a unique ID, cohort, program and status.
- **Read:** View all students and search by ID, name, cohort or program.
- **Update:** Edit a student's name, cohort, program and enrollment status.
- **Delete:** Delete a profile only when it has no linked assessment, attendance or activity rows. If history exists, change the enrollment status to Withdrawn so the academic record is preserved.

Student changes are saved to the active database and refresh the dashboard metrics. Attendance and assessment registers also allow staff to save and reopen class records for correction.

## 9. Running and deployment

For Windows 11, run `setup_windows.bat` once and `run_windows.bat` to start the Flask site. The app serves both the frontend and API, so only one terminal/server is needed. Open `http://127.0.0.1:5000`.

All environments use PostgreSQL. Configure Supabase PostgreSQL with a private `DATABASE_URL`, and deploy the Flask app to Railway using the included `Procfile` and deployment guide. Credentials must never be committed into the project or shared in screenshots.

## 10. Test evidence

The automated tests cover the health and dashboard pages, the 12-student starter dataset, student CRUD, prevention of deleting a student with linked records and analytics endpoints. The included starter ETL is designed to load 12 students, 6 subjects, 216 assessment records, 864 attendance records and 72 activity records into the configured PostgreSQL database.

A real Supabase connection and Railway deployment must still be configured and verified by the project owner.

## 11. Conclusion

The project demonstrates how raw academic CSVs can be transformed into quality-checked relational data and visual summaries through a small, maintainable ETL workflow. It combines a local web dashboard, student CRUD and multiple analytical charts. The modular structure makes it possible to replace the starter data, rerun ETL and deploy the same PostgreSQL-backed application to Railway.
