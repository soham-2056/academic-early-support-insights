"""ETL step 3: derive analysis features and save reusable analytics files."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
ANALYTICS = ROOT / "data" / "analytics"


def read_clean(name: str) -> pd.DataFrame:
    path = PROCESSED / f"{name}_clean.csv"
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


def build_analytics_exports(students, subjects, assessments, attendance, activity) -> dict[str, pd.DataFrame]:
    students = students.copy()
    subjects = subjects.copy()
    a = assessments.copy()
    t = attendance.copy()
    c = activity.copy()
    if not a.empty:
        if "score_valid" in a:
            a = a[a["score_valid"].astype(str).str.lower().isin(["true", "1", "yes"])].copy()
        a["score_percent"] = pd.to_numeric(a["score_percent"], errors="coerce")
    if not t.empty and "attendance_valid" in t:
        t = t[t["attendance_valid"].astype(str).str.lower().isin(["true", "1", "yes"])].copy()
    if not c.empty and "activity_valid" in c:
        c = c[c["activity_valid"].astype(str).str.lower().isin(["true", "1", "yes"])].copy()

    final = a[a["assessment_type"].astype(str).str.lower().eq("final")] if not a.empty else a
    score_base = final if not final.empty else a
    score_by_student = (score_base.groupby("student_id", as_index=False)["score_percent"].mean()
                        .rename(columns={"score_percent": "average_score_pct"})) if not score_base.empty else pd.DataFrame(columns=["student_id", "average_score_pct"])
    if not t.empty:
        attendance_by_student = t.groupby("student_id").agg(attended_sessions=("attended_sessions", "sum"),
                    scheduled_sessions=("scheduled_sessions", "sum")).reset_index()
        attendance_by_student["attendance_rate_pct"] = (attendance_by_student["attended_sessions"] /
                    attendance_by_student["scheduled_sessions"].replace(0, pd.NA) * 100).round(1)
    else:
        attendance_by_student = pd.DataFrame(columns=["student_id", "attended_sessions", "scheduled_sessions", "attendance_rate_pct"])
    if not c.empty:
        activity_by_student = c.groupby("student_id").agg(resources_viewed=("resources_viewed", "sum"),
                    assignments_submitted=("assignments_submitted", "sum"), discussion_posts=("discussion_posts", "sum")).reset_index()
    else:
        activity_by_student = pd.DataFrame(columns=["student_id", "resources_viewed", "assignments_submitted", "discussion_posts"])

    student_summary = students.merge(score_by_student, on="student_id", how="left")
    student_summary = student_summary.merge(attendance_by_student, on="student_id", how="left")
    student_summary = student_summary.merge(activity_by_student, on="student_id", how="left")
    for col in ("attended_sessions", "scheduled_sessions", "resources_viewed", "assignments_submitted", "discussion_posts"):
        if col in student_summary:
            student_summary[col] = pd.to_numeric(student_summary[col], errors="coerce").fillna(0)
    if not score_base.empty and not subjects.empty:
        pass_data = score_base.merge(subjects[["subject_id", "pass_mark_percent"]], on="subject_id", how="left")
        pass_data["pass_mark_percent"] = pd.to_numeric(pass_data["pass_mark_percent"], errors="coerce").fillna(40)
        pass_by_student = pass_data.assign(passed=pass_data["score_percent"] >= pass_data["pass_mark_percent"]).groupby("student_id", as_index=False)["passed"].mean()
        pass_by_student["pass_rate_pct"] = (pass_by_student.pop("passed") * 100).round(1)
        student_summary = student_summary.merge(pass_by_student, on="student_id", how="left")
    else:
        student_summary["pass_rate_pct"] = pd.NA
    if "attendance_rate_pct" in student_summary:
        student_summary["attendance_rate_pct"] = student_summary["attendance_rate_pct"].round(1)

    if not a.empty and not subjects.empty:
        subj = a[a["assessment_type"].astype(str).str.lower().eq("final")]
        if subj.empty:
            subj = a
        subject_summary = subj.groupby("subject_id", as_index=False).agg(average_score_pct=("score_percent", "mean"), students_assessed=("student_id", "nunique"))
        pass_data = subj.merge(subjects[["subject_id", "pass_mark_percent"]], on="subject_id", how="left")
        pass_data["pass_mark_percent"] = pd.to_numeric(pass_data["pass_mark_percent"], errors="coerce").fillna(40)
        pass_by_subject = pass_data.assign(passed=pass_data["score_percent"] >= pass_data["pass_mark_percent"]).groupby("subject_id", as_index=False)["passed"].mean()
        pass_by_subject["pass_rate_pct"] = pass_by_subject.pop("passed") * 100
        subject_summary = subject_summary.merge(pass_by_subject, on="subject_id", how="left").merge(subjects, on="subject_id", how="left")
        subject_summary = subject_summary.round(1)
    else:
        subject_summary = pd.DataFrame(columns=["subject_id", "subject_name", "average_score_pct", "pass_rate_pct", "students_assessed"])

    if not t.empty:
        attendance_weekly = t.groupby("week", as_index=False).agg(attended_sessions=("attended_sessions", "sum"), scheduled_sessions=("scheduled_sessions", "sum"))
        attendance_weekly["attendance_rate_pct"] = (attendance_weekly["attended_sessions"] / attendance_weekly["scheduled_sessions"].replace(0, pd.NA) * 100).round(1)
    else:
        attendance_weekly = pd.DataFrame(columns=["week", "attended_sessions", "scheduled_sessions", "attendance_rate_pct"])

    # Student-by-subject fact table: useful for subject-level comparisons and student drill-downs.
    if not a.empty:
        student_subject = a.groupby(["student_id", "subject_id"], as_index=False).agg(average_score_pct=("score_percent", "mean"), assessment_records=("assessment_record_id", "count"))
    else:
        student_subject = pd.DataFrame(columns=["student_id", "subject_id", "average_score_pct", "assessment_records"])
    if not t.empty:
        t_subject = t.groupby(["student_id", "subject_id"], as_index=False).agg(attended_sessions=("attended_sessions", "sum"), scheduled_sessions=("scheduled_sessions", "sum"))
        t_subject["attendance_rate_pct"] = (t_subject["attended_sessions"] / t_subject["scheduled_sessions"].replace(0, pd.NA) * 100).round(1)
        student_subject = student_subject.merge(t_subject, on=["student_id", "subject_id"], how="outer")
    if not c.empty:
        c_subject = c.groupby(["student_id", "subject_id"], as_index=False).agg(resources_viewed=("resources_viewed", "sum"), assignments_submitted=("assignments_submitted", "sum"), discussion_posts=("discussion_posts", "sum"))
        student_subject = student_subject.merge(c_subject, on=["student_id", "subject_id"], how="outer")
    student_subject = student_subject.merge(students[["student_id", "cohort", "program"] + (["student_name"] if "student_name" in students else [])], on="student_id", how="left")
    student_subject = student_subject.merge(subjects[["subject_id", "subject_name"]], on="subject_id", how="left")
    student_subject = student_subject.round(1)

    assessment_detail = a.merge(students[["student_id", "cohort", "program"] + (["student_name"] if "student_name" in students else [])], on="student_id", how="left")
    assessment_detail = assessment_detail.merge(subjects[["subject_id", "subject_name"]], on="subject_id", how="left")
    activity_summary = c.merge(students[["student_id", "cohort", "program"]], on="student_id", how="left").merge(subjects[["subject_id", "subject_name"]], on="subject_id", how="left")

    return {
        "student_summary.csv": student_summary,
        "student_subject_summary.csv": student_subject,
        "subject_summary.csv": subject_summary,
        "assessment_detail.csv": assessment_detail,
        "attendance_weekly.csv": attendance_weekly,
        "activity_detail.csv": activity_summary,
    }


def run_preprocessing() -> dict[str, pd.DataFrame]:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    ANALYTICS.mkdir(parents=True, exist_ok=True)
    students, subjects = read_clean("students"), read_clean("subjects")
    assessments, attendance, activity = read_clean("assessments"), read_clean("attendance"), read_clean("course_activity")
    exports = build_analytics_exports(students, subjects, assessments, attendance, activity)
    for filename, frame in exports.items():
        frame.to_csv(ANALYTICS / filename, index=False)
    print("PREPROCESS: " + ", ".join(f"{name}={len(frame)} rows" for name, frame in exports.items()))
    return exports


if __name__ == "__main__":
    run_preprocessing()
