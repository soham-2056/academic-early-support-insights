
"""PostgreSQL database connection shared by the Flask app and ETL loader.

This project uses PostgreSQL only. Configure DATABASE_URL in the local .env
file or as a Vercel environment variable before starting the app or ETL loader.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.pool import NullPool

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")


def _database_url() -> str:
    """Read and normalize a PostgreSQL URL; never silently fall back to SQLite."""
    raw_url = os.getenv("DATABASE_URL", "").strip()

    if not raw_url:
        raise RuntimeError(
            "PostgreSQL is required but DATABASE_URL is not configured. "
            "Create a .env file from .env.example and paste your local or hosted "
            "PostgreSQL connection URL into DATABASE_URL. On Vercel, add "
            "DATABASE_URL in the project's Environment Variables settings."
        )

    try:
        parsed = make_url(raw_url)
    except Exception as exc:
        raise RuntimeError(
            "DATABASE_URL is not a valid SQLAlchemy database URL."
        ) from exc

    if parsed.drivername in {
        "postgres",
        "postgresql",
        "postgresql+psycopg",
    }:
        parsed = parsed.set(drivername="postgresql+psycopg2")

    elif parsed.drivername != "postgresql+psycopg2":
        raise RuntimeError(
            "This project now uses PostgreSQL only. DATABASE_URL must start "
            "with postgres:// or postgresql://."
        )

    # Supabase requires TLS. Preserve an explicitly supplied sslmode value.
    host = (parsed.host or "").lower()

    if "supabase" in host and "sslmode" not in parsed.query:
        parsed = parsed.update_query_dict({"sslmode": "require"})

    return parsed.render_as_string(hide_password=False)


DATABASE_URL = _database_url()
IS_POSTGRES = True

# Serverless-friendly database connection.
# NullPool prevents each Vercel serverless instance from maintaining
# its own persistent SQLAlchemy connection pool.
# Supabase Transaction Pooler manages the database connections.
engine: Engine = create_engine(
    DATABASE_URL,
    future=True,
    poolclass=NullPool,
    connect_args={
        "connect_timeout": 10
    },
)


SCHEMA = [
    """CREATE TABLE IF NOT EXISTS students (
        student_id VARCHAR(30) PRIMARY KEY,
        student_name VARCHAR(120),
        cohort VARCHAR(40) NOT NULL,
        program VARCHAR(120) NOT NULL,
        enrollment_status VARCHAR(20) NOT NULL DEFAULT 'Active'
    )""",

    """CREATE TABLE IF NOT EXISTS subjects (
        subject_id VARCHAR(30) PRIMARY KEY,
        subject_name VARCHAR(160) NOT NULL,
        pass_mark_percent NUMERIC(5,2) NOT NULL DEFAULT 40,
        term VARCHAR(40)
    )""",

    """CREATE TABLE IF NOT EXISTS assessments (
        assessment_record_id VARCHAR(50) PRIMARY KEY,
        student_id VARCHAR(30) NOT NULL REFERENCES students(student_id),
        subject_id VARCHAR(30) NOT NULL REFERENCES subjects(subject_id),
        assessment_type VARCHAR(30) NOT NULL,
        score NUMERIC(9,2),
        max_score NUMERIC(9,2),
        assessment_date DATE,
        score_percent NUMERIC(7,2),
        score_valid BOOLEAN DEFAULT TRUE
    )""",

    """CREATE TABLE IF NOT EXISTS attendance (
        attendance_record_id VARCHAR(50) PRIMARY KEY,
        student_id VARCHAR(30) NOT NULL REFERENCES students(student_id),
        subject_id VARCHAR(30) NOT NULL REFERENCES subjects(subject_id),
        week VARCHAR(20),
        scheduled_sessions INTEGER,
        attended_sessions INTEGER,
        attendance_valid BOOLEAN DEFAULT TRUE,
        session_date DATE
    )""",

    """CREATE TABLE IF NOT EXISTS course_activity (
        activity_record_id VARCHAR(50) PRIMARY KEY,
        student_id VARCHAR(30) NOT NULL REFERENCES students(student_id),
        subject_id VARCHAR(30) NOT NULL REFERENCES subjects(subject_id),
        resources_viewed INTEGER DEFAULT 0,
        assignments_submitted INTEGER DEFAULT 0,
        discussion_posts INTEGER DEFAULT 0,
        activity_valid BOOLEAN DEFAULT TRUE
    )""",
]


def init_database() -> None:
    """Create PostgreSQL tables and safe additive migrations."""

    with engine.begin() as conn:

        for statement in SCHEMA:
            conn.execute(text(statement))

        inspector = inspect(conn)

        student_columns = {
            c["name"] for c in inspector.get_columns("students")
        }

        if "student_name" not in student_columns:
            conn.execute(
                text(
                    "ALTER TABLE students "
                    "ADD COLUMN student_name VARCHAR(120)"
                )
            )

        activity_columns = {
            c["name"] for c in inspector.get_columns("course_activity")
        }

        if "activity_valid" not in activity_columns:
            conn.execute(
                text(
                    "ALTER TABLE course_activity "
                    "ADD COLUMN activity_valid BOOLEAN DEFAULT TRUE"
                )
            )

        attendance_columns = {
            c["name"] for c in inspector.get_columns("attendance")
        }

        if "session_date" not in attendance_columns:
            conn.execute(
                text(
                    "ALTER TABLE attendance "
                    "ADD COLUMN session_date DATE"
                )
            )

        # Database indexes
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS "
                "idx_assessments_student_type "
                "ON assessments(student_id, assessment_type)"
            )
        )

        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS "
                "idx_assessments_subject "
                "ON assessments(subject_id)"
            )
        )

        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS "
                "idx_attendance_student_week "
                "ON attendance(student_id, week)"
            )
        )

        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS "
                "idx_activity_student_subject "
                "ON course_activity(student_id, subject_id)"
            )
        )

        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS "
                "idx_students_status "
                "ON students(enrollment_status)"
            )
        )

        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS "
                "idx_attendance_session_date "
                "ON attendance(session_date, subject_id)"
            )
        )

        conn.execute(
            text(
                """CREATE UNIQUE INDEX IF NOT EXISTS
                uq_attendance_student_subject_date
                ON attendance(student_id, subject_id, session_date)
                WHERE session_date IS NOT NULL"""
            )
        )


def check_database_connection() -> None:
    """Raise a useful error if PostgreSQL cannot be reached."""

    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))


def read_table(table_name: str):
    """Return a pandas DataFrame for one whitelisted PostgreSQL table."""

    import pandas as pd

    allowed = {
        "students",
        "subjects",
        "assessments",
        "attendance",
        "course_activity",
    }

    if table_name not in allowed:
        raise ValueError("Unsupported table")

    with engine.connect() as conn:
        return pd.read_sql(
            text(f"SELECT * FROM {table_name}"),
            conn,
        )


def read_query(sql: str, params: dict | None = None):
    """Execute a read-only SQL query and return a pandas DataFrame."""

    import pandas as pd

    with engine.connect() as conn:
        return pd.read_sql(
            text(sql),
            conn,
            params=params or {},
        )


def execute_query(sql: str, params: dict | None = None) -> int:
    """Execute a database modification query inside a transaction."""

    with engine.begin() as conn:
        result = conn.execute(
            text(sql),
            params or {},
        )

        return int(result.rowcount or 0)


def database_label() -> str:
    """Describe the configured PostgreSQL host without exposing credentials."""

    host = (make_url(DATABASE_URL).host or "").lower()

    if "supabase" in host:
        return "PostgreSQL (Supabase)"

    if (
        os.getenv("VERCEL")
        or os.getenv("VERCEL_ENV")
    ):
        return "PostgreSQL (Supabase)" if "supabase" in host else "PostgreSQL"

    if os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("RAILWAY_PROJECT_ID"):
        return "PostgreSQL (Railway)"

    if host in {"localhost", "127.0.0.1", "::1"}:
        return "PostgreSQL (Local)"

    return "PostgreSQL"


if __name__ == "__main__":
    print("Checking PostgreSQL connection...")

    check_database_connection()
    init_database()

    print("PostgreSQL connected; schema is ready.")
