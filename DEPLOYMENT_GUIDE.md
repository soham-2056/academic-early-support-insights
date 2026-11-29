# Local PostgreSQL and Railway Deployment Guide

This project uses PostgreSQL only. The local development connection should point to the PostgreSQL database you have already created in pgAdmin. You do **not** need to create another database or execute the same schema query again.

## A. Connect to your existing pgAdmin PostgreSQL database

1. Open pgAdmin and make sure the PostgreSQL Server is running.
2. Note the existing database name, host, port, and login username. Typical local values are host `localhost`, port `5432`, and username `postgres`; use the exact values shown in your pgAdmin server properties.
3. In the project folder, copy `.env.example` to `.env` if `.env` does not already exist.
4. Set `DATABASE_URL` to your existing database. Example only:

```env
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/YOUR_EXISTING_DATABASE
FLASK_SECRET_KEY=replace-with-a-long-random-secret
FLASK_DEBUG=0
COOKIE_SECURE=0
```

Replace the password and database name. URL-encode special characters in the password (for example `@` becomes `%40`). Do not paste or commit `.env`.

5. Test the connection:

```powershell
.\.venv\Scripts\python.exe database.py
```

The code checks the connection using `SELECT 1`. It then ensures the project tables exist using `CREATE TABLE IF NOT EXISTS` and only adds a small number of missing columns when required. It does not drop or recreate your database.

### Existing tables / SQL query

The application expects these tables and columns, as defined in `sql/schema.sql`:

- `students`
- `subjects`
- `assessments`
- `attendance`
- `course_activity`

If you already ran the project's schema query and created these tables, do not run the query a second time. If your own query used different table or column names, compare it with `sql/schema.sql` first; the app queries the names above.

## B. Run the local application

Install dependencies and check the database:

```powershell
.\setup_windows.bat
```

Setup installs Python packages, checks the configured PostgreSQL connection, ensures the required tables are present, and asks whether to load the included starter CSVs. Choose `N` if your database already contains your own data. If you choose `Y`, the ETL upserts starter IDs using `ON CONFLICT` and does not delete unrelated rows. It does update rows with matching source IDs.

Start the website:

```powershell
.\run_windows.bat
```

Open <http://127.0.0.1:5000>. Check <http://127.0.0.1:5000/health>; the response should say `status: ok` and identify `PostgreSQL (Local)` when connected to your pgAdmin server.

## C. Run ETL stages separately

```powershell
.\.venv\Scripts\python.exe etl\extract.py
.\.venv\Scripts\python.exe etl\cleaning.py
.\.venv\Scripts\python.exe etl\preprocessing.py
.\.venv\Scripts\python.exe etl\load_database.py
```

Or run all stages:

```powershell
.\.venv\Scripts\python.exe etl\run_pipeline.py
```

Use `--replace-db` only when you intentionally want to remove all current academic rows and rebuild from source CSVs. Back up first.

## D. Railway + Supabase deployment (next stage)

A PostgreSQL server running on your laptop cannot be reached by a Railway-hosted website through `localhost`. For deployment, use a hosted PostgreSQL database such as Supabase.

1. Create or select the Supabase project.
2. Open Supabase **Connect** and copy its PostgreSQL connection URI. Use the Session Pooler when your local network requires IPv4, and keep `sslmode=require`.
3. Push the application to a private Git repository. Do not commit `.env`, `.venv`, real student CSVs, exports, or database dumps.
4. Deploy this repository to Railway as one Flask web service.
5. Set Railway Variables:
   - `DATABASE_URL`: Supabase PostgreSQL connection URI
   - `FLASK_SECRET_KEY`: a new long random secret
   - `FLASK_DEBUG`: `0`
   - `COOKIE_SECURE`: `1`
6. Deploy and check `/health`. It should report `status: ok` and `PostgreSQL (Supabase)` or the hosted provider label.
7. Load approved data into Supabase once using the ETL loader. Do not run `--replace-db` unless you intend to replace existing rows.

The Flask app serves both frontend pages and APIs, so this version needs only one Railway web service.

## E. Security before real student records

This is an academic demonstration project, not a certified student-information system. Before production use, add institutional authentication, role-based access control, CSRF protection, audit logs, backups and restore drills, retention policies, and formal data governance. Use synthetic or approved anonymized data during development. Review indicators are prompts for faculty review, not automated decisions.
