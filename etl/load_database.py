"""ETL step 4: upsert cleaned CSVs into the configured PostgreSQL database."""
from pathlib import Path
import argparse
import pandas as pd
from sqlalchemy import text
from database import engine, init_database, database_label

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
CONFIG = {
    "students": ("students_clean.csv", ["student_id", "student_name", "cohort", "program", "enrollment_status"], "student_id"),
    "subjects": ("subjects_clean.csv", ["subject_id", "subject_name", "pass_mark_percent", "term"], "subject_id"),
    "assessments": ("assessments_clean.csv", ["assessment_record_id", "student_id", "subject_id", "assessment_type", "score", "max_score", "assessment_date", "score_percent", "score_valid"], "assessment_record_id"),
    "attendance": ("attendance_clean.csv", ["attendance_record_id", "student_id", "subject_id", "week", "scheduled_sessions", "attended_sessions", "attendance_valid", "session_date"], "attendance_record_id"),
    "course_activity": ("course_activity_clean.csv", ["activity_record_id", "student_id", "subject_id", "resources_viewed", "assignments_submitted", "discussion_posts", "activity_valid"], "activity_record_id"),
}


def _python_value(value):
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, bool):
        return bool(value)
    if isinstance(value, (int, float, str)):
        return value
    return str(value)


def load_cleaned_data(replace: bool = False) -> dict[str, int]:
    init_database()
    totals = {}
    with engine.begin() as conn:
        if replace:
            # Explicit reset order respects foreign keys. Run only when intentionally
            # replacing the database with the source CSV contents.
            for table in ("course_activity", "attendance", "assessments", "subjects", "students"):
                conn.execute(text(f"DELETE FROM {table}"))
        for table, (filename, columns, key) in CONFIG.items():
            path = PROCESSED / filename
            if not path.exists():
                raise FileNotFoundError(f"Run cleaning first; missing {path}")
            frame = pd.read_csv(path)
            for col in columns:
                if col not in frame:
                    frame[col] = None
            frame = frame[columns]
            if frame.empty:
                totals[table] = 0
                continue
            bind_rows = [{col: _python_value(value) for col, value in row.items()} for row in frame.to_dict(orient="records")]
            placeholders = ", ".join(f":{c}" for c in columns)
            update_cols = [c for c in columns if c != key]
            updates = ", ".join(f"{c}=excluded.{c}" for c in update_cols)
            sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders}) ON CONFLICT ({key}) DO UPDATE SET {updates}"
            conn.execute(text(sql), bind_rows)
            totals[table] = len(bind_rows)
    print(f"LOAD: {database_label()} <- " + ", ".join(f"{k}={v}" for k, v in totals.items()))
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load cleaned academic data into the configured database.")
    parser.add_argument("--replace", action="store_true", help="Delete existing academic rows before loading source CSVs. Use only when intentionally resetting the database.")
    args = parser.parse_args()
    if args.replace:
        answer = input("This will replace all academic rows in the configured database. Type REPLACE to continue: ")
        if answer != "REPLACE":
            raise SystemExit("Cancelled; database was not changed.")
    load_cleaned_data(replace=args.replace)
