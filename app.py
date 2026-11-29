"""Academic Performance and Early-Support Insights web application.

Flask serves both the dashboard pages and the JSON API. PostgreSQL is required;
configure DATABASE_URL in .env locally or in Railway service variables.
"""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pandas as pd
from flask import Flask, abort, jsonify, render_template, request, send_file
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from database import engine, init_database, read_query, read_table, database_label, check_database_connection

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "processed"
load_dotenv(ROOT / ".env")
app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "local-development-only-change-for-deployment")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "0") == "1",
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
)

# PostgreSQL is required. Fail startup immediately if the database is unavailable.
check_database_connection()
init_database()


def _bool_mask(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip().str.lower().isin(["true", "1", "t", "yes"])


def _records(frame: pd.DataFrame) -> list[dict]:
    if frame is None or frame.empty:
        return []
    # JSON serialization converts NaN/NaT to null and dates to strings.
    import json
    return json.loads(frame.to_json(orient="records", date_format="iso"))


def _clean_frame(frame: pd.DataFrame, flag_column: str) -> pd.DataFrame:
    if frame.empty:
        return frame
    if flag_column in frame.columns:
        return frame[_bool_mask(frame[flag_column])].copy()
    return frame


def datasets():
    students = read_table("students")
    subjects = read_table("subjects")
    assessments = _clean_frame(read_table("assessments"), "score_valid")
    attendance = _clean_frame(read_table("attendance"), "attendance_valid")
    activity = _clean_frame(read_table("course_activity"), "activity_valid")
    if not assessments.empty:
        assessments["score_percent"] = pd.to_numeric(assessments["score_percent"], errors="coerce")
        assessments = assessments.dropna(subset=["score_percent"])
    for frame, columns in ((attendance, ["attended_sessions", "scheduled_sessions"]),
                           (activity, ["resources_viewed", "assignments_submitted", "discussion_posts"])):
        for column in columns:
            if column in frame:
                frame[column] = pd.to_numeric(frame[column], errors="coerce").fillna(0)
    return students, subjects, assessments, attendance, activity


def build_review(students, subjects, assessments, attendance, activity):
    """Create transparent faculty-review prompts; missing data is not a failure."""
    if students.empty:
        return pd.DataFrame()
    score_source = assessments
    if not assessments.empty and "assessment_type" in assessments:
        final = assessments[assessments["assessment_type"].astype(str).str.lower().eq("final")]
        if not final.empty:
            score_source = final
    scores = (score_source.groupby("student_id")["score_percent"].mean().rename("avg_score")
              if not score_source.empty else pd.Series(dtype="float64", name="avg_score"))

    if not attendance.empty:
        grouped = attendance.groupby("student_id").agg(attended=("attended_sessions", "sum"),
                                                         scheduled=("scheduled_sessions", "sum"))
        attendance_rate = (grouped["attended"] / grouped["scheduled"].replace(0, pd.NA) * 100).rename("attendance")
    else:
        attendance_rate = pd.Series(dtype="float64", name="attendance")

    if not activity.empty:
        cols = ["resources_viewed", "assignments_submitted", "discussion_posts"]
        totals = activity.groupby("student_id")[cols].sum().sum(axis=1)
        subject_count = max(1, int(subjects["subject_id"].nunique())) if not subjects.empty else 1
        engagement = (totals / (45 * subject_count) * 100).rename("engagement_pct")
    else:
        engagement = pd.Series(dtype="float64", name="engagement_pct")

    metrics = pd.concat([scores, attendance_rate, engagement], axis=1)
    metrics.index.name = "student_id"
    metrics = metrics.reset_index()
    metrics = students[["student_id", "student_name", "cohort", "program"]].merge(metrics, on="student_id", how="left")
    reasons = []
    for row in metrics.itertuples(index=False):
        flags = []
        if pd.notna(row.attendance) and row.attendance < 75:
            flags.append("Attendance below 75%")
        if pd.notna(row.avg_score) and row.avg_score < 40:
            flags.append("Average marks below 40%")
        if pd.notna(row.engagement_pct) and row.engagement_pct < 40:
            flags.append("Low course activity (below 40%)")
        reasons.append(", ".join(flags))
    metrics["review_reasons"] = reasons
    return metrics[metrics["review_reasons"] != ""].round(1)


def _pass_rate(frame: pd.DataFrame, subjects: pd.DataFrame) -> float:
    if frame.empty or subjects.empty:
        return 0.0
    joined = frame.merge(subjects[["subject_id", "pass_mark_percent"]], on="subject_id", how="left")
    joined["pass_mark_percent"] = pd.to_numeric(joined["pass_mark_percent"], errors="coerce").fillna(40)
    return float((joined["score_percent"] >= joined["pass_mark_percent"]).mean() * 100)


@app.get("/")
def index():
    return render_template("index.html", database_label=database_label())


@app.get("/attendance")
def attendance_page():
    return render_template("attendance.html")


@app.get("/student/<student_id>")
def student_performance_page(student_id):
    return render_template("student_performance.html", student_id=student_id)


@app.get("/assessments")
def assessments_page():
    return render_template("assessments.html")


@app.get("/health")
def health():
    try:
        check_database_connection()
        return jsonify({"status": "ok", "database": database_label()})
    except Exception:
        app.logger.exception("PostgreSQL health check failed")
        return jsonify({"status": "error", "database": database_label()}), 503


@app.get("/api/summary")
def summary():
    students, subjects, assessments, attendance, activity = datasets()
    statuses = students.get("enrollment_status", pd.Series("Active", index=students.index)).astype(str).str.lower()
    active_count = int(statuses.eq("active").sum()) if not students.empty else 0
    final = assessments[assessments["assessment_type"].astype(str).str.lower().eq("final")] if not assessments.empty else assessments
    score_frame = final if not final.empty else assessments
    average = round(float(score_frame["score_percent"].mean()), 1) if not score_frame.empty else 0.0
    attended = float(attendance["attended_sessions"].sum()) if not attendance.empty else 0.0
    scheduled = float(attendance["scheduled_sessions"].sum()) if not attendance.empty else 0.0
    attendance_rate = round(attended / scheduled * 100, 1) if scheduled else 0.0
    pass_rate = round(_pass_rate(score_frame, subjects), 1)
    review = build_review(students, subjects, assessments, attendance, activity)
    return jsonify({"students": active_count, "total_students": int(len(students)),
                    "average_score": average, "attendance_rate": attendance_rate,
                    "pass_rate": pass_rate, "review_count": int(len(review)),
                    "database": database_label()})


@app.get("/api/subjects")
def subject_summary():
    _, subjects, assessments, _, _ = datasets()
    if assessments.empty or subjects.empty:
        return jsonify([])
    final = assessments[assessments["assessment_type"].astype(str).str.lower().eq("final")]
    final = final if not final.empty else assessments
    result = final.groupby("subject_id", as_index=False).agg(
        avg_score=("score_percent", "mean"), students_assessed=("student_id", "nunique"))
    result = result.merge(subjects[["subject_id", "subject_name", "pass_mark_percent"]], on="subject_id", how="left")
    def subject_pass_rate(row):
        threshold = float(row["pass_mark_percent"]) if pd.notna(row["pass_mark_percent"]) else 40.0
        values = final.loc[final["subject_id"] == row["subject_id"], "score_percent"]
        return float((values >= threshold).mean() * 100) if len(values) else 0.0
    result["pass_rate"] = result.apply(subject_pass_rate, axis=1)
    return jsonify(_records(result.round(1)))


@app.get("/api/review")
def review():
    students, subjects, assessments, attendance, activity = datasets()
    return jsonify(_records(build_review(students, subjects, assessments, attendance, activity)))


@app.get("/api/attendance-trend")
def attendance_trend():
    _, _, _, attendance, _ = datasets()
    if attendance.empty:
        return jsonify([])
    if "week" not in attendance:
        attendance["week"] = ""
    grouped = attendance.groupby("week", dropna=False).agg(
        attended=("attended_sessions", "sum"), scheduled=("scheduled_sessions", "sum")).reset_index()
    grouped = grouped[grouped["scheduled"] > 0]
    grouped["attendance_rate"] = (grouped["attended"] / grouped["scheduled"] * 100).round(1)
    return jsonify(_records(grouped[["week", "attendance_rate"]]))


@app.get("/api/score-distribution")
def score_distribution():
    _, _, assessments, _, _ = datasets()
    if assessments.empty:
        return jsonify([])
    bins = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100.0001]
    labels = ["0–9", "10–19", "20–29", "30–39", "40–49", "50–59", "60–69", "70–79", "80–89", "90–100"]
    categories = pd.cut(assessments["score_percent"], bins=bins, labels=labels, right=False, include_lowest=True)
    counts = categories.value_counts(sort=False).reindex(labels, fill_value=0)
    return jsonify([{"band": str(label), "records": int(count)} for label, count in counts.items()])


@app.get("/api/activity-summary")
def activity_summary():
    _, _, _, _, activity = datasets()
    cols = ["resources_viewed", "assignments_submitted", "discussion_posts"]
    if activity.empty:
        return jsonify({c: 0 for c in cols})
    return jsonify({col: int(activity[col].sum()) for col in cols})


@app.get("/api/cohort-summary")
def cohort_summary():
    students, _, assessments, _, _ = datasets()
    if students.empty or assessments.empty:
        return jsonify([])
    final = assessments[assessments["assessment_type"].astype(str).str.lower().eq("final")]
    final = final if not final.empty else assessments
    scores = final.groupby("student_id", as_index=False)["score_percent"].mean()
    merged = students.merge(scores, on="student_id", how="inner")
    if merged.empty:
        return jsonify([])
    grouped = merged.groupby("cohort", as_index=False).agg(average_score=("score_percent", "mean"), students=("student_id", "nunique"))
    return jsonify(_records(grouped.round(1)))


@app.route("/api/students", methods=["GET", "POST"])
def students_api():
    if request.method == "GET":
        query = request.args.get("q", "").strip().lower()
        students = read_table("students")
        if query:
            mask = students.astype(str).apply(lambda col: col.str.lower().str.contains(query, na=False)).any(axis=1)
            students = students[mask]
        students = students.sort_values("student_id") if not students.empty else students
        return jsonify(_records(students))

    payload = request.get_json(silent=True) or {}
    student_id = str(payload.get("student_id", "")).strip().upper()
    student_name = str(payload.get("student_name", payload.get("full_name", ""))).strip()
    cohort = str(payload.get("cohort", "")).strip()
    program = str(payload.get("program", "")).strip()
    status = str(payload.get("enrollment_status", "Active")).strip().title()
    valid_status = {"Active", "On Leave", "Graduated", "Withdrawn"}
    if not student_id or len(student_id) > 30 or not cohort or not program or status not in valid_status:
        return jsonify({"error": "Student ID (max 30 characters), cohort, program and a valid status are required."}), 400
    try:
        with engine.begin() as conn:
            exists = conn.execute(text("SELECT 1 FROM students WHERE student_id=:student_id"), {"student_id": student_id}).first()
            if exists:
                return jsonify({"error": f"Student ID {student_id} already exists. Use Edit to update it."}), 409
            conn.execute(text("""INSERT INTO students (student_id, student_name, cohort, program, enrollment_status)
                VALUES (:student_id, :student_name, :cohort, :program, :status)"""),
                {"student_id": student_id, "student_name": student_name or None,
                 "cohort": cohort, "program": program, "status": status})
        return jsonify({"message": f"Student {student_id} added successfully."}), 201
    except IntegrityError:
        return jsonify({"error": f"Student ID {student_id} already exists."}), 409
    except Exception:
        app.logger.exception("Student create failed")
        return jsonify({"error": "Could not add the student. Check the server terminal for details."}), 500


@app.route("/api/students/<student_id>", methods=["PUT", "DELETE"])
def student_record_api(student_id):
    try:
        with engine.begin() as conn:
            found = conn.execute(text("SELECT 1 FROM students WHERE student_id=:student_id"), {"student_id": student_id}).first()
            if not found:
                return jsonify({"error": "Student not found."}), 404
            if request.method == "DELETE":
                linked = {}
                for table in ("assessments", "attendance", "course_activity"):
                    linked[table] = int(conn.execute(text(f"SELECT COUNT(*) FROM {table} WHERE student_id=:student_id"), {"student_id": student_id}).scalar_one())
                if any(linked.values()):
                    return jsonify({"error": "This student has linked academic records. Change the status to Withdrawn instead of deleting, so history is preserved."}), 409
                conn.execute(text("DELETE FROM students WHERE student_id=:student_id"), {"student_id": student_id})
                return jsonify({"message": f"Student {student_id} deleted."})

            payload = request.get_json(silent=True) or {}
            student_name = str(payload.get("student_name", payload.get("full_name", ""))).strip()
            cohort = str(payload.get("cohort", "")).strip()
            program = str(payload.get("program", "")).strip()
            status = str(payload.get("enrollment_status", "Active")).strip().title()
            if not cohort or not program or status not in {"Active", "On Leave", "Graduated", "Withdrawn"}:
                return jsonify({"error": "Cohort, program and a valid enrollment status are required."}), 400
            conn.execute(text("""UPDATE students SET student_name=:student_name, cohort=:cohort,
                program=:program, enrollment_status=:status WHERE student_id=:student_id"""),
                {"student_id": student_id, "student_name": student_name or None,
                 "cohort": cohort, "program": program, "status": status})
            return jsonify({"message": f"Student {student_id} updated successfully."})
    except Exception:
        app.logger.exception("Student update/delete failed")
        return jsonify({"error": "Database operation failed. Check the server terminal for details."}), 500


@app.get("/api/metadata")
def metadata_api():
    students = read_query("SELECT student_id, cohort, program FROM students WHERE lower(coalesce(enrollment_status,'active'))='active' ORDER BY student_id")
    subjects = read_query("SELECT subject_id, subject_name FROM subjects ORDER BY subject_name")
    classes = students[["cohort", "program"]].drop_duplicates().sort_values(["cohort", "program"]).to_dict(orient="records") if not students.empty else []
    return jsonify({"students": _records(students), "subjects": _records(subjects), "classes": classes})


@app.route("/api/assessments", methods=["GET", "POST"])
def assessments_api():
    if request.method == "GET":
        date_filter = request.args.get("date", "").strip()
        subject = request.args.get("subject_id", "").strip()
        cohort = request.args.get("cohort", "").strip()
        program = request.args.get("program", "").strip()
        kind = request.args.get("assessment_type", "").strip().title()
        if date_filter and subject and cohort and program and kind:
            frame = read_query("""SELECT s.student_id, s.program, a.assessment_record_id, a.score, a.max_score, a.score_percent
                FROM students s LEFT JOIN assessments a ON a.student_id=s.student_id AND a.subject_id=:subject
                AND a.assessment_date=:date_filter AND lower(a.assessment_type)=lower(:kind)
                WHERE s.cohort=:cohort AND s.program=:program AND lower(coalesce(s.enrollment_status,'active'))='active'
                ORDER BY s.student_id""", {"subject": subject, "date_filter": date_filter, "kind": kind, "cohort": cohort, "program": program})
            return jsonify(_records(frame))
        frame = read_query("SELECT assessment_record_id, student_id, subject_id, assessment_type, score, max_score, assessment_date, score_percent FROM assessments ORDER BY assessment_date DESC LIMIT 1000")
        return jsonify(_records(frame))

    payload = request.get_json(silent=True) or {}
    date_value = str(payload.get("date", "")).strip()
    subject = str(payload.get("subject_id", "")).strip().upper()
    cohort = str(payload.get("cohort", "")).strip()
    program = str(payload.get("program", "")).strip()
    kind = str(payload.get("assessment_type", "")).strip().title()
    records = payload.get("records")
    try:
        date.fromisoformat(date_value)
        maximum = float(payload.get("max_score", 100))
    except (ValueError, TypeError):
        return jsonify({"error": "Enter a valid date and positive maximum score."}), 400
    if not all([subject, cohort, program]) or kind not in {"Quiz", "Midterm", "Final"} or maximum <= 0 or not isinstance(records, list) or not records:
        return jsonify({"error": "Date, class, subject, assessment type, maximum score and roster marks are required."}), 400
    import uuid
    try:
        with engine.begin() as conn:
            for item in records:
                sid = str(item.get("student_id", "")).strip().upper()
                try:
                    score = float(item.get("score"))
                except (TypeError, ValueError):
                    return jsonify({"error": f"Enter a numeric score for {sid or 'the student'}."}), 400
                if not sid or score < 0 or score > maximum:
                    return jsonify({"error": f"Scores must be between 0 and {maximum:g}. Check {sid or 'the student'}."}), 400
                active = conn.execute(text("""SELECT 1 FROM students WHERE student_id=:sid AND cohort=:cohort
                    AND program=:program AND lower(coalesce(enrollment_status,'active'))='active'"""),
                    {"sid": sid, "cohort": cohort, "program": program}).first()
                if not active:
                    return jsonify({"error": f"{sid} is not in the selected active class."}), 400
                existing = conn.execute(text("""SELECT assessment_record_id FROM assessments WHERE student_id=:sid
                    AND subject_id=:subject AND assessment_date=:date_value AND lower(assessment_type)=lower(:kind)
                    ORDER BY assessment_record_id LIMIT 1"""), {"sid": sid, "subject": subject, "date_value": date_value, "kind": kind}).first()
                pct = round(score / maximum * 100, 2)
                if existing:
                    conn.execute(text("""UPDATE assessments SET score=:score, max_score=:maximum,
                        score_percent=:pct, score_valid=:valid WHERE assessment_record_id=:record_id"""),
                        {"score": score, "maximum": maximum, "pct": pct, "valid": True, "record_id": existing[0]})
                else:
                    record_id = "ASM" + uuid.uuid4().hex[:18].upper()
                    conn.execute(text("""INSERT INTO assessments (assessment_record_id,student_id,subject_id,
                        assessment_type,score,max_score,assessment_date,score_percent,score_valid)
                        VALUES (:record_id,:sid,:subject,:kind,:score,:maximum,:date_value,:pct,:valid)"""),
                        {"record_id": record_id, "sid": sid, "subject": subject, "kind": kind,
                         "score": score, "maximum": maximum, "date_value": date_value, "pct": pct, "valid": True})
        return jsonify({"message": f"{kind} marks saved for {len(records)} students."})
    except Exception:
        app.logger.exception("Assessment roster save failed")
        return jsonify({"error": "Could not save marks. Check the selected class, subject and server terminal."}), 400


@app.route("/api/attendance", methods=["GET", "POST"])
def attendance_api():
    if request.method == "GET":
        date_filter = request.args.get("date", "").strip()
        subject = request.args.get("subject_id", "").strip()
        cohort = request.args.get("cohort", "").strip()
        program = request.args.get("program", "").strip()
        if not all([date_filter, subject, cohort, program]):
            return jsonify({"error": "Date, subject, cohort and program are required."}), 400
        frame = read_query("""SELECT s.student_id, s.cohort, s.program, a.attendance_record_id, a.attended_sessions
            FROM students s LEFT JOIN attendance a ON a.student_id=s.student_id AND a.subject_id=:subject
            AND a.session_date=:date_filter WHERE s.cohort=:cohort AND s.program=:program
            AND lower(coalesce(s.enrollment_status,'active'))='active' ORDER BY s.student_id""",
            {"subject": subject, "date_filter": date_filter, "cohort": cohort, "program": program})
        return jsonify(_records(frame))

    payload = request.get_json(silent=True) or {}
    date_value = str(payload.get("date", "")).strip()
    subject = str(payload.get("subject_id", "")).strip().upper()
    cohort = str(payload.get("cohort", "")).strip()
    program = str(payload.get("program", "")).strip()
    records = payload.get("records")
    try:
        date.fromisoformat(date_value)
    except ValueError:
        return jsonify({"error": "Date must use YYYY-MM-DD format."}), 400
    if not all([subject, cohort, program]) or not isinstance(records, list) or not records:
        return jsonify({"error": "Date, class, subject and at least one attendance entry are required."}), 400
    from datetime import date as date_type
    week_value = f"{date_value[:4]}-W{date_type.fromisoformat(date_value).isocalendar().week:02d}"
    import uuid
    try:
        with engine.begin() as conn:
            for item in records:
                sid = str(item.get("student_id", "")).strip().upper()
                status = str(item.get("status", "")).strip().lower()
                if not sid or status not in {"present", "absent"}:
                    return jsonify({"error": "Every student needs a valid Present or Absent value."}), 400
                active = conn.execute(text("""SELECT 1 FROM students WHERE student_id=:sid AND cohort=:cohort
                    AND program=:program AND lower(coalesce(enrollment_status,'active'))='active'"""),
                    {"sid": sid, "cohort": cohort, "program": program}).first()
                if not active:
                    return jsonify({"error": f"{sid} is not in the selected active class."}), 400
                existing = conn.execute(text("""SELECT attendance_record_id FROM attendance WHERE student_id=:sid
                    AND subject_id=:subject AND session_date=:date_value"""),
                    {"sid": sid, "subject": subject, "date_value": date_value}).first()
                attended = 1 if status == "present" else 0
                if existing:
                    conn.execute(text("""UPDATE attendance SET week=:week, scheduled_sessions=1,
                        attended_sessions=:attended, attendance_valid=:valid WHERE attendance_record_id=:record_id"""),
                        {"week": week_value, "attended": attended, "valid": True, "record_id": existing[0]})
                else:
                    record_id = "AT" + uuid.uuid4().hex[:18].upper()
                    conn.execute(text("""INSERT INTO attendance (attendance_record_id,student_id,subject_id,week,
                        scheduled_sessions,attended_sessions,attendance_valid,session_date)
                        VALUES (:record_id,:sid,:subject,:week,1,:attended,:valid,:date_value)"""),
                        {"record_id": record_id, "sid": sid, "subject": subject, "week": week_value,
                         "attended": attended, "valid": True, "date_value": date_value})
        return jsonify({"message": f"Attendance saved for {len(records)} students. Saved entries can be reopened and edited."})
    except Exception:
        app.logger.exception("Daily attendance save failed")
        return jsonify({"error": "Could not save attendance. Check the selected subject and server terminal."}), 400


@app.get("/api/attendance/calendar")
def attendance_calendar_api():
    cohort = request.args.get("cohort", "").strip()
    program = request.args.get("program", "").strip()
    subject = request.args.get("subject_id", "").strip()
    year = request.args.get("year", "").strip()
    month = request.args.get("month", "").strip()
    if not all([cohort, program, subject, year, month]):
        return jsonify({"error": "Class, subject, year and month are required."}), 400
    try:
        year_int, month_int = int(year), int(month)
        start = date(year_int, month_int, 1)
        end = date(year_int + (month_int == 12), (month_int % 12) + 1, 1)
    except ValueError:
        return jsonify({"error": "Invalid calendar month."}), 400
    frame = read_query("""SELECT a.session_date AS attendance_date, COUNT(*) AS marked_students,
        SUM(CASE WHEN a.attended_sessions > 0 THEN 1 ELSE 0 END) AS present_count,
        SUM(CASE WHEN a.attended_sessions = 0 THEN 1 ELSE 0 END) AS absent_count
        FROM attendance a JOIN students s ON s.student_id=a.student_id
        WHERE a.session_date >= :start AND a.session_date < :end AND a.subject_id=:subject
        AND s.cohort=:cohort AND s.program=:program GROUP BY a.session_date ORDER BY a.session_date""",
        {"start": start.isoformat(), "end": end.isoformat(), "subject": subject, "cohort": cohort, "program": program})
    if not frame.empty:
        frame["attendance_date"] = frame["attendance_date"].astype(str).str[:10]
    return jsonify(_records(frame))


@app.get("/api/student/<student_id>/performance")
def student_performance(student_id):
    student = read_query("SELECT student_id, student_name, cohort, program, enrollment_status FROM students WHERE student_id=:sid", {"sid": student_id})
    if student.empty:
        return jsonify({"error": "Student not found."}), 404
    marks = read_query("""SELECT a.assessment_date,a.subject_id,COALESCE(sb.subject_name,a.subject_id) AS subject_name,
        a.assessment_type,a.score,a.max_score,a.score_percent FROM assessments a
        LEFT JOIN subjects sb ON sb.subject_id=a.subject_id WHERE a.student_id=:sid
        AND COALESCE(a.score_valid, TRUE)=TRUE ORDER BY a.assessment_date,a.subject_id,a.assessment_type""", {"sid": student_id})
    attendance = read_query("""SELECT a.session_date,a.week,a.subject_id,COALESCE(sb.subject_name,a.subject_id) AS subject_name,
        a.scheduled_sessions,a.attended_sessions FROM attendance a LEFT JOIN subjects sb ON sb.subject_id=a.subject_id
        WHERE a.student_id=:sid AND COALESCE(a.attendance_valid, TRUE)=TRUE ORDER BY a.session_date,a.week""", {"sid": student_id})
    activity = read_query("SELECT subject_id,resources_viewed,assignments_submitted,discussion_posts FROM course_activity WHERE student_id=:sid AND COALESCE(activity_valid, TRUE)=TRUE ORDER BY subject_id", {"sid": student_id})
    if not marks.empty:
        marks["score_percent"] = pd.to_numeric(marks["score_percent"], errors="coerce")
        marks = marks.dropna(subset=["score_percent"])
    attended = float(pd.to_numeric(attendance.get("attended_sessions", pd.Series(dtype=float)), errors="coerce").fillna(0).sum())
    scheduled = float(pd.to_numeric(attendance.get("scheduled_sessions", pd.Series(dtype=float)), errors="coerce").fillna(0).sum())
    average = float(marks["score_percent"].mean()) if not marks.empty else None
    activity_cols = ["resources_viewed", "assignments_submitted", "discussion_posts"]
    activity_total = sum(float(pd.to_numeric(activity.get(col, pd.Series(dtype=float)), errors="coerce").fillna(0).sum()) for col in activity_cols)
    return jsonify({"student": _records(student)[0], "assessments": _records(marks), "attendance": _records(attendance),
                    "activity": _records(activity), "metrics": {
                        "average_score": round(average, 1) if average is not None else None,
                        "attendance_rate": round(attended / scheduled * 100, 1) if scheduled else None,
                        "activity_events": int(activity_total),
                        "subjects_assessed": int(marks["subject_id"].nunique()) if not marks.empty else 0}})


@app.route("/download/<filename>")
def download(filename):
    allowed = {"students_clean.csv", "subjects_clean.csv", "assessments_clean.csv", "attendance_clean.csv",
               "course_activity_clean.csv"}
    if filename not in allowed:
        abort(404)
    path = DATA / filename
    if not path.exists():
        abort(404)
    return send_file(path, as_attachment=True)


@app.errorhandler(Exception)
def handle_unexpected_error(error):
    if request.path.startswith("/api/"):
        app.logger.exception("API request failed")
        return jsonify({"error": "The server could not complete this request. Check the server terminal for details."}), 500
    raise error


@app.after_request
def security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Cache-Control", "no-store")
    return response


if __name__ == "__main__":
    debug = os.getenv("FLASK_DEBUG", "0").strip() == "1"
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), debug=debug)
