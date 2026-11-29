"""ETL step 1: locate and read source CSV files."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
REQUIRED = {
    "students": ["student_id", "cohort", "program"],
    "subjects": ["subject_id", "subject_name"],
    "assessments": ["assessment_record_id", "student_id", "subject_id", "assessment_type", "score", "max_score"],
    "attendance": ["attendance_record_id", "student_id", "subject_id", "scheduled_sessions", "attended_sessions"],
    "course_activity": ["activity_record_id", "student_id", "subject_id"],
}


def extract_sources() -> dict[str, pd.DataFrame]:
    """Read all source files and validate required headers."""
    sources = {}
    for name, columns in REQUIRED.items():
        path = RAW_DIR / f"{name}.csv"
        if not path.exists():
            raise FileNotFoundError(f"Missing source file: {path}")
        frame = pd.read_csv(path, dtype={"student_id": "string", "subject_id": "string"})
        missing = [column for column in columns if column not in frame.columns]
        if missing:
            raise ValueError(f"{path.name} is missing required columns: {', '.join(missing)}")
        sources[name] = frame
    calendar_path = RAW_DIR / "academic_calendar.csv"
    if calendar_path.exists():
        sources["academic_calendar"] = pd.read_csv(calendar_path)
    else:
        sources["academic_calendar"] = pd.DataFrame()
    print("EXTRACT: " + ", ".join(f"{name}={len(df)} rows" for name, df in sources.items()))
    return sources


if __name__ == "__main__":
    extract_sources()
