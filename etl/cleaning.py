"""ETL STEP 2 - BASIC DATA CLEANING WITH PANDAS.

This is deliberately written with simple Pandas operations so it is easy to
understand and explain in a Data Engineering lab practical.

Run directly:
    python etl/cleaning.py

Or as part of the complete ETL pipeline:
    python etl/run_pipeline.py
"""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"


def clean_id(column):
    """Remove extra spaces and make IDs consistent (for example, stu01 -> STU01)."""
    return column.astype("string").str.strip().str.upper().replace("", pd.NA)


def clean_text(column):
    """Remove leading/trailing spaces and convert blank strings to missing values."""
    return column.astype("string").str.strip().replace("", pd.NA)


def run_cleaning():
    PROCESSED.mkdir(parents=True, exist_ok=True)
    issues = []

    # -------------------------------------------------------------
    # 1. STUDENTS: standardize text, remove missing IDs and duplicates
    # -------------------------------------------------------------
    students = pd.read_csv(RAW / "students.csv", dtype=str)
    if "student_name" not in students.columns:
        students["student_name"] = students.get("full_name", "")

    students["student_id"] = clean_id(students["student_id"])
    students["student_name"] = clean_text(students["student_name"])
    students["cohort"] = clean_text(students["cohort"])
    students["program"] = clean_text(students["program"])

    before = len(students)
    students = students.dropna(subset=["student_id", "cohort", "program"])
    issues.append({"dataset": "students", "issue": "Rows missing student ID, cohort or program removed", "records_affected": before - len(students)})

    before = len(students)
    students = students.drop_duplicates(subset="student_id", keep="first")
    issues.append({"dataset": "students", "issue": "Duplicate student IDs removed", "records_affected": before - len(students)})

    if "enrollment_status" not in students.columns:
        students["enrollment_status"] = "Active"
    students["enrollment_status"] = clean_text(students["enrollment_status"]).fillna("Active").str.title()
    students["student_name"] = students["student_name"].fillna("")
    students = students[["student_id", "student_name", "cohort", "program", "enrollment_status"]]
    students.to_csv(PROCESSED / "students_clean.csv", index=False)

    # Keep valid IDs so other files can be checked against the student list.
    student_ids = set(students["student_id"])

    # -------------------------------------------------------------
    # 2. SUBJECTS: standardize names and make pass marks numeric
    # -------------------------------------------------------------
    subjects = pd.read_csv(RAW / "subjects.csv", dtype=str)
    subjects["subject_id"] = clean_id(subjects["subject_id"])
    subjects["subject_name"] = clean_text(subjects["subject_name"])

    if "pass_mark_percent" not in subjects.columns:
        subjects["pass_mark_percent"] = 40
    subjects["pass_mark_percent"] = pd.to_numeric(subjects["pass_mark_percent"], errors="coerce")
    subjects["pass_mark_percent"] = subjects["pass_mark_percent"].fillna(40).clip(0, 100)
    if "term" not in subjects.columns:
        subjects["term"] = ""
    subjects["term"] = clean_text(subjects["term"]).fillna("")

    before = len(subjects)
    subjects = subjects.dropna(subset=["subject_id", "subject_name"])
    subjects = subjects.drop_duplicates(subset="subject_id", keep="first")
    issues.append({"dataset": "subjects", "issue": "Rows with missing or duplicate subject IDs removed", "records_affected": before - len(subjects)})
    subjects = subjects[["subject_id", "subject_name", "pass_mark_percent", "term"]]
    subjects.to_csv(PROCESSED / "subjects_clean.csv", index=False)
    subject_ids = set(subjects["subject_id"])

    # -------------------------------------------------------------
    # 3. ASSESSMENTS: convert marks to numbers and validate the scale
    # -------------------------------------------------------------
    assessments = pd.read_csv(RAW / "assessments.csv")
    assessments["student_id"] = clean_id(assessments["student_id"])
    assessments["subject_id"] = clean_id(assessments["subject_id"])
    assessments = assessments.drop_duplicates(subset="assessment_record_id", keep="first")
    assessments["score"] = pd.to_numeric(assessments["score"], errors="coerce")
    assessments["max_score"] = pd.to_numeric(assessments["max_score"], errors="coerce")
    assessments["assessment_date"] = pd.to_datetime(assessments["assessment_date"], errors="coerce")

    # A mark is valid only when it is between zero and the maximum mark,
    # and its student and subject exist in their master CSV files.
    valid_marks = (
        assessments["score"].notna()
        & assessments["max_score"].notna()
        & (assessments["max_score"] > 0)
        & (assessments["score"] >= 0)
        & (assessments["score"] <= assessments["max_score"])
        & assessments["student_id"].isin(student_ids)
        & assessments["subject_id"].isin(subject_ids)
    )
    assessments["score_valid"] = valid_marks
    assessments["score_percent"] = (assessments["score"] / assessments["max_score"] * 100).where(valid_marks)
    assessments["assessment_date"] = assessments["assessment_date"].dt.strftime("%Y-%m-%d")
    issues.append({"dataset": "assessments", "issue": "Invalid marks or unknown student/subject references flagged", "records_affected": int((~valid_marks).sum())})
    assessments.to_csv(PROCESSED / "assessments_clean.csv", index=False)

    # -------------------------------------------------------------
    # 4. ATTENDANCE: validate attended sessions against scheduled sessions
    # -------------------------------------------------------------
    attendance = pd.read_csv(RAW / "attendance.csv")
    attendance["student_id"] = clean_id(attendance["student_id"])
    attendance["subject_id"] = clean_id(attendance["subject_id"])
    attendance = attendance.drop_duplicates(subset="attendance_record_id", keep="first")
    attendance["scheduled_sessions"] = pd.to_numeric(attendance["scheduled_sessions"], errors="coerce")
    attendance["attended_sessions"] = pd.to_numeric(attendance["attended_sessions"], errors="coerce")

    valid_attendance = (
        attendance["scheduled_sessions"].notna()
        & attendance["attended_sessions"].notna()
        & (attendance["scheduled_sessions"] > 0)
        & (attendance["attended_sessions"] >= 0)
        & (attendance["attended_sessions"] <= attendance["scheduled_sessions"])
        & attendance["student_id"].isin(student_ids)
        & attendance["subject_id"].isin(subject_ids)
    )
    attendance["attendance_valid"] = valid_attendance
    attendance["attendance_rate"] = (
        attendance["attended_sessions"] / attendance["scheduled_sessions"] * 100
    ).where(valid_attendance)
    if "week" not in attendance.columns:
        attendance["week"] = ""
    if "session_date" not in attendance.columns:
        attendance["session_date"] = pd.NA
    attendance["session_date"] = pd.to_datetime(attendance["session_date"], errors="coerce").dt.strftime("%Y-%m-%d")
    issues.append({"dataset": "attendance", "issue": "Invalid session counts or unknown references flagged", "records_affected": int((~valid_attendance).sum())})
    attendance.to_csv(PROCESSED / "attendance_clean.csv", index=False)

    # -------------------------------------------------------------
    # 5. COURSE ACTIVITY: make activity counts numeric and non-negative
    # -------------------------------------------------------------
    activity = pd.read_csv(RAW / "course_activity.csv")
    activity["student_id"] = clean_id(activity["student_id"])
    activity["subject_id"] = clean_id(activity["subject_id"])
    activity = activity.drop_duplicates(subset="activity_record_id", keep="first")

    activity_columns = ["resources_viewed", "assignments_submitted", "discussion_posts"]
    for column in activity_columns:
        activity[column] = pd.to_numeric(activity[column], errors="coerce")

    valid_activity = (
        activity[activity_columns].notna().all(axis=1)
        & (activity[activity_columns] >= 0).all(axis=1)
        & activity["student_id"].isin(student_ids)
        & activity["subject_id"].isin(subject_ids)
    )
    activity["activity_valid"] = valid_activity
    issues.append({"dataset": "course_activity", "issue": "Missing/negative activity or unknown references flagged", "records_affected": int((~valid_activity).sum())})
    activity.to_csv(PROCESSED / "course_activity_clean.csv", index=False)

    # -------------------------------------------------------------
    # 6. ACADEMIC CALENDAR: check dates (optional source CSV)
    # -------------------------------------------------------------
    calendar_path = RAW / "academic_calendar.csv"
    if calendar_path.exists():
        calendar = pd.read_csv(calendar_path)
        for column in ("start_date", "end_date"):
            if column in calendar.columns:
                calendar[column] = pd.to_datetime(calendar[column], errors="coerce")
        if "start_date" in calendar.columns and "end_date" in calendar.columns:
            bad_dates = (calendar["start_date"].isna() | calendar["end_date"].isna()
                         | (calendar["end_date"] < calendar["start_date"]))
            issues.append({"dataset": "academic_calendar", "issue": "Invalid or reversed calendar dates flagged", "records_affected": int(bad_dates.sum())})
        for column in ("start_date", "end_date"):
            if column in calendar.columns:
                calendar[column] = calendar[column].dt.strftime("%Y-%m-%d")
        calendar.to_csv(PROCESSED / "academic_calendar_clean.csv", index=False)

    # -------------------------------------------------------------
    # 7. QUALITY REPORT: save counts of rows cleaned or flagged
    # -------------------------------------------------------------
    quality_report = pd.DataFrame(issues)
    quality_report.to_csv(PROCESSED / "data_quality_report.csv", index=False)

    result = {
        "students": students,
        "subjects": subjects,
        "assessments": assessments,
        "attendance": attendance,
        "course_activity": activity,
        "quality": quality_report,
    }

    print("\nDATA CLEANING COMPLETE")
    print(f"Unique students: {len(students)}")
    print(f"Subjects: {len(subjects)}")
    print(f"Assessment rows: {len(assessments)}")
    print(f"Attendance rows: {len(attendance)}")
    print(f"Course activity rows: {len(activity)}")
    print(f"Quality report: {PROCESSED / 'data_quality_report.csv'}")
    return result


if __name__ == "__main__":
    run_cleaning()
