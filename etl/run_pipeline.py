"""Run the full, beginner-friendly ETL pipeline."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from etl.extract import extract_sources
from etl.cleaning import run_cleaning
from etl.preprocessing import run_preprocessing


def main():
    parser = argparse.ArgumentParser(description="Academic Insights ETL: extract -> clean -> preprocess -> load")
    parser.add_argument("--skip-load", action="store_true", help="Create cleaned and analytics CSV outputs without loading the database.")
    parser.add_argument("--replace-db", action="store_true", help="Replace all database rows with the cleaned source CSV contents (asks for confirmation).")
    args = parser.parse_args()
    print("\n[1/4] EXTRACT")
    extract_sources()
    print("\n[2/4] CLEAN")
    cleaned = run_cleaning()
    print("\n[3/4] PREPROCESS")
    exports = run_preprocessing()
    load_result = None
    if not args.skip_load:
        from etl.load_database import load_cleaned_data
        print("\n[4/4] LOAD")
        replace = False
        if args.replace_db:
            if input("Replace all rows in the configured database? Type REPLACE: ") != "REPLACE":
                raise SystemExit("Cancelled; database not changed.")
            replace = True
        load_result = load_cleaned_data(replace=replace)
    else:
        print("\n[4/4] LOAD skipped (--skip-load)")
    report = {
        "students_clean": int(len(cleaned["students"])),
        "subjects_clean": int(len(cleaned["subjects"])),
        "assessment_rows": int(len(cleaned["assessments"])),
        "attendance_rows": int(len(cleaned["attendance"])),
        "analytics_files": {name: int(len(frame)) for name, frame in exports.items()},
        "database_load": load_result,
    }
    print("\nETL COMPLETE")
    print(json.dumps(report, indent=2, default=str))


if __name__ == "__main__":
    main()
