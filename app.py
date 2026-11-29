"""
Academic Performance and Early-Support Insights

Flask application with:
- Academic dashboard and KPI APIs
- Subject performance and cohort comparisons
- Attendance management and calendar
- Assessment management
- Student management
- Individual student performance
- Early-support review prompts
- PostgreSQL / Supabase integration
- Short-lived dataset caching
- Database performance logging

The database schema and ETL pipeline are managed separately.
"""

from __future__ import annotations

import json
import os
import uuid

from datetime import date
from pathlib import Path
from threading import Lock
from time import perf_counter

import pandas as pd

from dotenv import load_dotenv

from flask import (
    Flask,
    abort,
    jsonify,
    render_template,
    request,
    send_file,
)

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from werkzeug.exceptions import HTTPException

from database import (
    engine,
    read_query,
    database_label,
    check_database_connection,
)


# ============================================================
# 1. APPLICATION CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parent

DATA = ROOT / "data" / "processed"

load_dotenv(ROOT / ".env")

app = Flask(__name__)

app.logger.setLevel("INFO")

app.secret_key = os.getenv(
    "FLASK_SECRET_KEY",
    "local-development-only-change-for-deployment"
)

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=(
        os.getenv("COOKIE_SECURE", "0") == "1"
    ),
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
)


# ============================================================
# 2. DASHBOARD DATA CACHE
# ============================================================

DATASET_CACHE_TTL_SECONDS = 30

_dataset_cache_lock = Lock()

_dataset_cache_data = None

_dataset_cache_loaded_at = 0.0


def invalidate_dataset_cache():
    """
    Clear cached dashboard data after a successful database write.

    This prevents updated records from remaining in the cache.
    """

    global _dataset_cache_data
    global _dataset_cache_loaded_at

    with _dataset_cache_lock:

        _dataset_cache_data = None

        _dataset_cache_loaded_at = 0.0

    app.logger.info(
        "DATASET CACHE INVALIDATED"
    )


# ============================================================
# 3. GENERAL HELPER FUNCTIONS
# ============================================================

def _bool_mask(series: pd.Series) -> pd.Series:
    """
    Convert common true-like values into a Boolean mask.
    """

    return (
        series.astype(str)
        .str.strip()
        .str.lower()
        .isin(["true", "1", "t", "yes"])
    )


def _records(frame: pd.DataFrame) -> list[dict]:
    """
    Convert a DataFrame into JSON-safe Python records.

    Missing values become null.
    Dates become ISO-formatted strings.
    """

    if frame is None or frame.empty:
        return []

    return json.loads(
        frame.to_json(
            orient="records",
            date_format="iso"
        )
    )


def _display_student_names(
    frame: pd.DataFrame
) -> pd.DataFrame:
    """
    Use 'Name not provided' as a display-only fallback.

    This does not update the database or invent names.
    """

    if (
        frame is None
        or frame.empty
        or "student_name" not in frame.columns
    ):
        return frame

    result = frame.copy()

    names = (
        result["student_name"]
        .fillna("")
        .astype(str)
        .str.strip()
    )

    result["student_name"] = names.where(
        names.ne(""),
        "Name not provided"
    )

    return result


def _normalise_student_name(value) -> str | None:
    """
    Convert empty values and display placeholders into SQL NULL.
    """

    name = str(value or "").strip()

    if not name:
        return None

    if name.casefold() == "name not provided":
        return None

    return name


def _clean_frame(
    frame: pd.DataFrame,
    flag_column: str
) -> pd.DataFrame:
    """
    Retain only valid rows when a validity column exists.
    """

    if frame.empty:
        return frame

    if flag_column in frame.columns:

        return frame[
            _bool_mask(frame[flag_column])
        ].copy()

    return frame


# ============================================================
# 4. LOAD DATA FROM POSTGRESQL
# ============================================================

def _load_datasets_from_database():
    """
    Load the five dashboard tables using one database connection.

    Performance logs measure:
    - Connection acquisition
    - Individual table reads
    - Total database reads
    - Data cleaning
    - Total loading time

    This function does not modify database records.
    """

    total_started = perf_counter()

    connection_started = perf_counter()

    with engine.connect() as conn:

        connection_acquired = perf_counter()

        app.logger.info(
            "DATABASE CONNECTION ACQUIRE TIME: %.3f seconds",
            connection_acquired - connection_started
        )

        def timed_read(table_name: str) -> pd.DataFrame:

            read_started = perf_counter()

            # Table names are fixed constants, not user input.
            frame = pd.read_sql(
                text(f"SELECT * FROM {table_name}"),
                conn
            )

            app.logger.info(
                "DATABASE TABLE READ: "
                "table=%s rows=%d time=%.3f seconds",
                table_name,
                len(frame),
                perf_counter() - read_started
            )

            return frame

        students = timed_read("students")

        subjects = timed_read("subjects")

        assessments = timed_read("assessments")

        attendance = timed_read("attendance")

        activity = timed_read("course_activity")

        database_read_finished = perf_counter()

    app.logger.info(
        "DATABASE READ TOTAL: %.3f seconds",
        database_read_finished - connection_acquired
    )

    # --------------------------------------------------------
    # DATA CLEANING
    # --------------------------------------------------------

    cleaning_started = perf_counter()

    assessments = _clean_frame(
        assessments,
        "score_valid"
    )

    attendance = _clean_frame(
        attendance,
        "attendance_valid"
    )

    activity = _clean_frame(
        activity,
        "activity_valid"
    )

    if (
        not assessments.empty
        and "score_percent" in assessments.columns
    ):

        assessments["score_percent"] = pd.to_numeric(
            assessments["score_percent"],
            errors="coerce"
        )

        assessments = assessments.dropna(
            subset=["score_percent"]
        )

    numeric_columns = (
        (
            attendance,
            [
                "attended_sessions",
                "scheduled_sessions"
            ]
        ),
        (
            activity,
            [
                "resources_viewed",
                "assignments_submitted",
                "discussion_posts"
            ]
        ),
    )

    for frame, columns in numeric_columns:

        for column in columns:

            if column in frame.columns:

                frame[column] = pd.to_numeric(
                    frame[column],
                    errors="coerce"
                ).fillna(0)

    # Display-only fallback.
    students = _display_student_names(students)

    app.logger.info(
        "DATA CLEANING TIME: %.3f seconds",
        perf_counter() - cleaning_started
    )

    app.logger.info(
        "DATASETS TOTAL: %.3f seconds",
        perf_counter() - total_started
    )

    return (
        students,
        subjects,
        assessments,
        attendance,
        activity
    )


# ============================================================
# 5. CACHED DATASET ACCESS
# ============================================================

def datasets():
    """
    Return cached dashboard data when it is still fresh.

    Cache benefits:
    - Avoid repeated PostgreSQL connections.
    - Avoid repeated reads of all five tables.
    - Allow dashboard and student-list requests to share data.
    - Return independent DataFrame copies to avoid cache mutation.

    Cache duration: 30 seconds.
    """

    global _dataset_cache_data
    global _dataset_cache_loaded_at

    with _dataset_cache_lock:

        now = perf_counter()

        cache_is_fresh = (
            _dataset_cache_data is not None
            and (
                now - _dataset_cache_loaded_at
                < DATASET_CACHE_TTL_SECONDS
            )
        )

        if cache_is_fresh:

            app.logger.info(
                "DATASET CACHE HIT: age=%.3f seconds",
                now - _dataset_cache_loaded_at
            )

            return tuple(
                frame.copy(deep=True)
                for frame in _dataset_cache_data
            )

        app.logger.info(
            "DATASET CACHE MISS: loading from PostgreSQL"
        )

        loaded = _load_datasets_from_database()

        _dataset_cache_data = tuple(
            frame.copy(deep=True)
            for frame in loaded
        )

        _dataset_cache_loaded_at = perf_counter()

        return tuple(
            frame.copy(deep=True)
            for frame in _dataset_cache_data
        )


# ============================================================
# 6. EARLY-SUPPORT REVIEW CALCULATIONS
# ============================================================

def build_review(
    students: pd.DataFrame,
    subjects: pd.DataFrame,
    assessments: pd.DataFrame,
    attendance: pd.DataFrame,
    activity: pd.DataFrame
) -> pd.DataFrame:
    """
    Generate faculty review prompts.

    Conditions:
    - Attendance below 75%
    - Average marks below 40%
    - Course engagement below 40%

    Missing data does not automatically count as failure.
    """

    if students.empty:
        return pd.DataFrame()

    # --------------------------------------------------------
    # ASSESSMENT SCORES
    # --------------------------------------------------------

    score_source = assessments

    if (
        not assessments.empty
        and "assessment_type" in assessments.columns
    ):

        final = assessments[
            assessments["assessment_type"]
            .astype(str)
            .str.lower()
            .eq("final")
        ]

        if not final.empty:
            score_source = final

    if not score_source.empty:

        scores = (
            score_source
            .groupby("student_id")["score_percent"]
            .mean()
            .rename("avg_score")
        )

    else:

        scores = pd.Series(
            dtype="float64",
            name="avg_score"
        )

    # --------------------------------------------------------
    # ATTENDANCE RATE
    # --------------------------------------------------------

    if not attendance.empty:

        grouped = attendance.groupby(
            "student_id"
        ).agg(
            attended=("attended_sessions", "sum"),
            scheduled=("scheduled_sessions", "sum")
        )

        attendance_rate = (
            grouped["attended"]
            / grouped["scheduled"].replace(0, pd.NA)
            * 100
        ).rename("attendance")

    else:

        attendance_rate = pd.Series(
            dtype="float64",
            name="attendance"
        )

    # --------------------------------------------------------
    # COURSE ENGAGEMENT
    # --------------------------------------------------------

    if not activity.empty:

        columns = [
            "resources_viewed",
            "assignments_submitted",
            "discussion_posts"
        ]

        totals = (
            activity
            .groupby("student_id")[columns]
            .sum()
            .sum(axis=1)
        )

        subject_count = (
            max(
                1,
                int(subjects["subject_id"].nunique())
            )
            if not subjects.empty
            else 1
        )

        engagement = (
            totals / (45 * subject_count) * 100
        ).rename("engagement_pct")

    else:

        engagement = pd.Series(
            dtype="float64",
            name="engagement_pct"
        )

    # --------------------------------------------------------
    # COMBINE METRICS
    # --------------------------------------------------------

    metrics = pd.concat(
        [
            scores,
            attendance_rate,
            engagement
        ],
        axis=1
    )

    metrics.index.name = "student_id"

    metrics = metrics.reset_index()

    required_student_columns = [
        "student_id",
        "student_name",
        "cohort",
        "program"
    ]

    metrics = students[
        required_student_columns
    ].merge(
        metrics,
        on="student_id",
        how="left"
    )

    # --------------------------------------------------------
    # REVIEW REASONS
    # --------------------------------------------------------

    reasons = []

    for row in metrics.itertuples(index=False):

        flags = []

        if (
            pd.notna(row.attendance)
            and row.attendance < 75
        ):

            flags.append(
                "Attendance below 75%"
            )

        if (
            pd.notna(row.avg_score)
            and row.avg_score < 40
        ):

            flags.append(
                "Average marks below 40%"
            )

        if (
            pd.notna(row.engagement_pct)
            and row.engagement_pct < 40
        ):

            flags.append(
                "Low course activity (below 40%)"
            )

        reasons.append(", ".join(flags))

    metrics["review_reasons"] = reasons

    return (
        metrics[
            metrics["review_reasons"] != ""
        ]
        .round(1)
    )


# ============================================================
# 7. PASS RATE CALCULATION
# ============================================================

def _pass_rate(
    frame: pd.DataFrame,
    subjects: pd.DataFrame
) -> float:
    """
    Calculate pass rate based on each subject's pass mark.
    """

    if frame.empty or subjects.empty:
        return 0.0

    joined = frame.merge(
        subjects[
            [
                "subject_id",
                "pass_mark_percent"
            ]
        ],
        on="subject_id",
        how="left"
    )

    joined["pass_mark_percent"] = pd.to_numeric(
        joined["pass_mark_percent"],
        errors="coerce"
    ).fillna(40)

    return float(
        (
            joined["score_percent"]
            >= joined["pass_mark_percent"]
        ).mean() * 100
    )


# ============================================================
# 8. HTML PAGE ROUTES
# ============================================================

@app.get("/")
def index():

    return render_template(
        "index.html",
        database_label=database_label()
    )


@app.get("/attendance")
def attendance_page():

    return render_template(
        "attendance.html"
    )


@app.get("/student/<student_id>")
def student_performance_page(student_id):

    return render_template(
        "student_performance.html",
        student_id=student_id
    )


@app.get("/assessments")
def assessments_page():

    return render_template(
        "assessments.html"
    )


# ============================================================
# 9. HEALTH CHECK
# ============================================================

@app.get("/health")
def health():

    try:

        check_database_connection()

        return jsonify({
            "status": "ok",
            "database": database_label()
        })

    except Exception:

        app.logger.exception(
            "PostgreSQL health check failed"
        )

        return jsonify({
            "status": "error",
            "database": database_label()
        }), 503


# ============================================================
# 10. MAIN DASHBOARD API
# ============================================================

@app.get("/api/dashboard")
def dashboard_data():
    """
    Return all KPI and chart data in one API request.
    """

    request_started = perf_counter()

    (
        students,
        subjects,
        assessments,
        attendance,
        activity
    ) = datasets()

    datasets_finished = perf_counter()

    # --------------------------------------------------------
    # KPI SUMMARY
    # --------------------------------------------------------

    statuses = students.get(
        "enrollment_status",
        pd.Series("Active", index=students.index)
    ).astype(str).str.lower()

    active_count = (
        int(statuses.eq("active").sum())
        if not students.empty
        else 0
    )

    final = (
        assessments[
            assessments["assessment_type"]
            .astype(str)
            .str.lower()
            .eq("final")
        ]
        if not assessments.empty
        else assessments
    )

    score_frame = (
        final
        if not final.empty
        else assessments
    )

    average = (
        round(
            float(score_frame["score_percent"].mean()),
            1
        )
        if not score_frame.empty
        else 0.0
    )

    attended = (
        float(attendance["attended_sessions"].sum())
        if not attendance.empty
        else 0.0
    )

    scheduled = (
        float(attendance["scheduled_sessions"].sum())
        if not attendance.empty
        else 0.0
    )

    attendance_rate = (
        round(
            attended / scheduled * 100,
            1
        )
        if scheduled
        else 0.0
    )

    pass_rate = round(
        _pass_rate(score_frame, subjects),
        1
    )

    review_frame = build_review(
        students,
        subjects,
        assessments,
        attendance,
        activity
    )

    summary_data = {
        "students": active_count,
        "total_students": int(len(students)),
        "average_score": average,
        "attendance_rate": attendance_rate,
        "pass_rate": pass_rate,
        "review_count": int(len(review_frame)),
        "database": database_label()
    }

    # --------------------------------------------------------
    # SUBJECT PERFORMANCE
    # --------------------------------------------------------

    subjects_data = []

    if (
        not assessments.empty
        and not subjects.empty
    ):

        subject_source = (
            final
            if not final.empty
            else assessments
        )

        subject_frame = subject_source.groupby(
            "subject_id",
            as_index=False
        ).agg(
            avg_score=("score_percent", "mean"),
            students_assessed=("student_id", "nunique")
        )

        subject_frame = subject_frame.merge(
            subjects[
                [
                    "subject_id",
                    "subject_name",
                    "pass_mark_percent"
                ]
            ],
            on="subject_id",
            how="left"
        )

        def subject_pass_rate(row):

            threshold = (
                float(row["pass_mark_percent"])
                if pd.notna(row["pass_mark_percent"])
                else 40.0
            )

            values = subject_source.loc[
                subject_source["subject_id"]
                == row["subject_id"],
                "score_percent"
            ]

            return (
                float(
                    (values >= threshold).mean() * 100
                )
                if len(values)
                else 0.0
            )

        subject_frame["pass_rate"] = (
            subject_frame.apply(
                subject_pass_rate,
                axis=1
            )
        )

        subjects_data = _records(
            subject_frame.round(1)
        )

    # --------------------------------------------------------
    # ATTENDANCE TREND
    # --------------------------------------------------------

    trend_data = []

    if not attendance.empty:

        if "week" not in attendance.columns:
            attendance["week"] = ""

        trend_frame = attendance.groupby(
            "week",
            dropna=False
        ).agg(
            attended=("attended_sessions", "sum"),
            scheduled=("scheduled_sessions", "sum")
        ).reset_index()

        trend_frame = trend_frame[
            trend_frame["scheduled"] > 0
        ]

        trend_frame["attendance_rate"] = (
            trend_frame["attended"]
            / trend_frame["scheduled"]
            * 100
        ).round(1)

        trend_data = _records(
            trend_frame[
                [
                    "week",
                    "attendance_rate"
                ]
            ]
        )

    # --------------------------------------------------------
    # SCORE DISTRIBUTION
    # --------------------------------------------------------

    distribution_data = []

    if not assessments.empty:

        bins = [
            0,
            10,
            20,
            30,
            40,
            50,
            60,
            70,
            80,
            90,
            100.0001
        ]

        labels = [
            "0–9",
            "10–19",
            "20–29",
            "30–39",
            "40–49",
            "50–59",
            "60–69",
            "70–79",
            "80–89",
            "90–100"
        ]

        categories = pd.cut(
            assessments["score_percent"],
            bins=bins,
            labels=labels,
            right=False,
            include_lowest=True
        )

        counts = (
            categories
            .value_counts(sort=False)
            .reindex(labels, fill_value=0)
        )

        distribution_data = [
            {
                "band": str(label),
                "records": int(count)
            }
            for label, count in counts.items()
        ]

    # --------------------------------------------------------
    # COURSE ACTIVITY SUMMARY
    # --------------------------------------------------------

    activity_columns = [
        "resources_viewed",
        "assignments_submitted",
        "discussion_posts"
    ]

    if not activity.empty:

        activity_data = {
            column: int(activity[column].sum())
            for column in activity_columns
        }

    else:

        activity_data = {
            column: 0
            for column in activity_columns
        }

    # --------------------------------------------------------
    # COHORT PERFORMANCE
    # --------------------------------------------------------

    cohort_data = []

    if (
        not students.empty
        and not assessments.empty
    ):

        cohort_source = (
            final
            if not final.empty
            else assessments
        )

        scores = cohort_source.groupby(
            "student_id",
            as_index=False
        )["score_percent"].mean()

        merged = students.merge(
            scores,
            on="student_id",
            how="inner"
        )

        if not merged.empty:

            cohort_frame = merged.groupby(
                "cohort",
                as_index=False
            ).agg(
                average_score=("score_percent", "mean"),
                students=("student_id", "nunique")
            )

            cohort_data = _records(
                cohort_frame.round(1)
            )

    # --------------------------------------------------------
    # RESPONSE
    # --------------------------------------------------------

    response = jsonify({

        "summary": summary_data,

        "subjects": subjects_data,

        "attendance_trend": trend_data,

        "score_distribution": distribution_data,

        "activity_summary": activity_data,

        "cohort_summary": cohort_data,

        "review": _records(review_frame)

    })

    response_finished = perf_counter()

    app.logger.info(
        "DASHBOARD TIMING: "
        "database_and_datasets=%.3f seconds, "
        "calculations_and_response=%.3f seconds, "
        "total=%.3f seconds",
        datasets_finished - request_started,
        response_finished - datasets_finished,
        response_finished - request_started
    )

    return response


# ============================================================
# 11. SUMMARY API
# ============================================================

@app.get("/api/summary")
def summary():

    (
        students,
        subjects,
        assessments,
        attendance,
        activity
    ) = datasets()

    statuses = students.get(
        "enrollment_status",
        pd.Series("Active", index=students.index)
    ).astype(str).str.lower()

    active_count = (
        int(statuses.eq("active").sum())
        if not students.empty
        else 0
    )

    final = (
        assessments[
            assessments["assessment_type"]
            .astype(str)
            .str.lower()
            .eq("final")
        ]
        if not assessments.empty
        else assessments
    )

    score_frame = (
        final
        if not final.empty
        else assessments
    )

    average = (
        round(
            float(score_frame["score_percent"].mean()),
            1
        )
        if not score_frame.empty
        else 0.0
    )

    attended = (
        float(attendance["attended_sessions"].sum())
        if not attendance.empty
        else 0.0
    )

    scheduled = (
        float(attendance["scheduled_sessions"].sum())
        if not attendance.empty
        else 0.0
    )

    attendance_rate = (
        round(
            attended / scheduled * 100,
            1
        )
        if scheduled
        else 0.0
    )

    pass_rate = round(
        _pass_rate(score_frame, subjects),
        1
    )

    review_frame = build_review(
        students,
        subjects,
        assessments,
        attendance,
        activity
    )

    return jsonify({

        "students": active_count,

        "total_students": int(len(students)),

        "average_score": average,

        "attendance_rate": attendance_rate,

        "pass_rate": pass_rate,

        "review_count": int(len(review_frame)),

        "database": database_label()

    })


# ============================================================
# 12. SUBJECT SUMMARY API
# ============================================================

@app.get("/api/subjects")
def subject_summary():

    _, subjects, assessments, _, _ = datasets()

    if assessments.empty or subjects.empty:
        return jsonify([])

    final = assessments[
        assessments["assessment_type"]
        .astype(str)
        .str.lower()
        .eq("final")
    ]

    final = (
        final
        if not final.empty
        else assessments
    )

    result = final.groupby(
        "subject_id",
        as_index=False
    ).agg(
        avg_score=("score_percent", "mean"),
        students_assessed=("student_id", "nunique")
    )

    result = result.merge(
        subjects[
            [
                "subject_id",
                "subject_name",
                "pass_mark_percent"
            ]
        ],
        on="subject_id",
        how="left"
    )

    def subject_pass_rate(row):

        threshold = (
            float(row["pass_mark_percent"])
            if pd.notna(row["pass_mark_percent"])
            else 40.0
        )

        values = final.loc[
            final["subject_id"] == row["subject_id"],
            "score_percent"
        ]

        return (
            float((values >= threshold).mean() * 100)
            if len(values)
            else 0.0
        )

    result["pass_rate"] = result.apply(
        subject_pass_rate,
        axis=1
    )

    return jsonify(
        _records(result.round(1))
    )


# ============================================================
# 13. EARLY-SUPPORT REVIEW API
# ============================================================

@app.get("/api/review")
def review():

    (
        students,
        subjects,
        assessments,
        attendance,
        activity
    ) = datasets()

    result = build_review(
        students,
        subjects,
        assessments,
        attendance,
        activity
    )

    return jsonify(
        _records(result)
    )


# ============================================================
# 14. ATTENDANCE TREND API
# ============================================================

@app.get("/api/attendance-trend")
def attendance_trend():

    _, _, _, attendance, _ = datasets()

    if attendance.empty:
        return jsonify([])

    if "week" not in attendance.columns:
        attendance["week"] = ""

    grouped = attendance.groupby(
        "week",
        dropna=False
    ).agg(
        attended=("attended_sessions", "sum"),
        scheduled=("scheduled_sessions", "sum")
    ).reset_index()

    grouped = grouped[
        grouped["scheduled"] > 0
    ]

    grouped["attendance_rate"] = (
        grouped["attended"]
        / grouped["scheduled"]
        * 100
    ).round(1)

    return jsonify(
        _records(
            grouped[
                [
                    "week",
                    "attendance_rate"
                ]
            ]
        )
    )


# ============================================================
# 15. SCORE DISTRIBUTION API
# ============================================================

@app.get("/api/score-distribution")
def score_distribution():

    _, _, assessments, _, _ = datasets()

    if assessments.empty:
        return jsonify([])

    bins = [
        0,
        10,
        20,
        30,
        40,
        50,
        60,
        70,
        80,
        90,
        100.0001
    ]

    labels = [
        "0–9",
        "10–19",
        "20–29",
        "30–39",
        "40–49",
        "50–59",
        "60–69",
        "70–79",
        "80–89",
        "90–100"
    ]

    categories = pd.cut(
        assessments["score_percent"],
        bins=bins,
        labels=labels,
        right=False,
        include_lowest=True
    )

    counts = (
        categories
        .value_counts(sort=False)
        .reindex(labels, fill_value=0)
    )

    return jsonify([
        {
            "band": str(label),
            "records": int(count)
        }
        for label, count in counts.items()
    ])


# ============================================================
# 16. ACTIVITY SUMMARY API
# ============================================================

@app.get("/api/activity-summary")
def activity_summary():

    _, _, _, _, activity = datasets()

    columns = [
        "resources_viewed",
        "assignments_submitted",
        "discussion_posts"
    ]

    if activity.empty:

        return jsonify({
            column: 0
            for column in columns
        })

    return jsonify({
        column: int(activity[column].sum())
        for column in columns
    })


# ============================================================
# 17. COHORT SUMMARY API
# ============================================================

@app.get("/api/cohort-summary")
def cohort_summary():

    students, _, assessments, _, _ = datasets()

    if students.empty or assessments.empty:
        return jsonify([])

    final = assessments[
        assessments["assessment_type"]
        .astype(str)
        .str.lower()
        .eq("final")
    ]

    final = (
        final
        if not final.empty
        else assessments
    )

    scores = final.groupby(
        "student_id",
        as_index=False
    )["score_percent"].mean()

    merged = students.merge(
        scores,
        on="student_id",
        how="inner"
    )

    if merged.empty:
        return jsonify([])

    grouped = merged.groupby(
        "cohort",
        as_index=False
    ).agg(
        average_score=("score_percent", "mean"),
        students=("student_id", "nunique")
    )

    return jsonify(
        _records(grouped.round(1))
    )


# ============================================================
# 18. STUDENT LIST AND CREATE API
# ============================================================

@app.route(
    "/api/students",
    methods=["GET", "POST"]
)
def students_api():

    # --------------------------------------------------------
    # GET STUDENTS
    # --------------------------------------------------------

    if request.method == "GET":

        query = (
            request.args.get("q", "")
            .strip()
            .lower()
        )

        # Reuse the dashboard cache rather than creating
        # another independent connection to PostgreSQL.
        students, _, _, _, _ = datasets()

        if query:

            mask = (
                students.astype(str)
                .apply(
                    lambda column: (
                        column.str.lower()
                        .str.contains(
                            query,
                            na=False,
                            regex=False
                        )
                    )
                )
                .any(axis=1)
            )

            students = students[mask]

        if not students.empty:

            students = students.sort_values(
                "student_id"
            )

        return jsonify(
            _records(students)
        )

    # --------------------------------------------------------
    # POST: CREATE STUDENT
    # --------------------------------------------------------

    payload = request.get_json(
        silent=True
    ) or {}

    student_id = str(
        payload.get("student_id", "")
    ).strip().upper()

    student_name = _normalise_student_name(
        payload.get(
            "student_name",
            payload.get("full_name", "")
        )
    )

    cohort = str(
        payload.get("cohort", "")
    ).strip()

    program = str(
        payload.get("program", "")
    ).strip()

    status = str(
        payload.get("enrollment_status", "Active")
    ).strip().title()

    valid_statuses = {
        "Active",
        "On Leave",
        "Graduated",
        "Withdrawn"
    }

    if (
        not student_id
        or len(student_id) > 30
        or not cohort
        or not program
        or status not in valid_statuses
    ):

        return jsonify({
            "error": (
                "Student ID (maximum 30 characters), cohort, "
                "program and a valid enrollment status are required."
            )
        }), 400

    try:

        with engine.begin() as conn:

            exists = conn.execute(
                text("""
                    SELECT 1
                    FROM students
                    WHERE student_id = :student_id
                """),
                {
                    "student_id": student_id
                }
            ).first()

            if exists:

                return jsonify({
                    "error": (
                        f"Student ID {student_id} already exists. "
                        "Use Edit to update it."
                    )
                }), 409

            conn.execute(
                text("""
                    INSERT INTO students (
                        student_id,
                        student_name,
                        cohort,
                        program,
                        enrollment_status
                    )
                    VALUES (
                        :student_id,
                        :student_name,
                        :cohort,
                        :program,
                        :status
                    )
                """),
                {
                    "student_id": student_id,
                    "student_name": student_name,
                    "cohort": cohort,
                    "program": program,
                    "status": status
                }
            )

        # Invalidate only after the transaction commits.
        invalidate_dataset_cache()

        return jsonify({
            "message": (
                f"Student {student_id} added successfully."
            )
        }), 201

    except IntegrityError:

        return jsonify({
            "error": (
                f"Student ID {student_id} already exists."
            )
        }), 409

    except Exception:

        app.logger.exception(
            "Student create failed"
        )

        return jsonify({
            "error": (
                "Could not add the student. "
                "Check the server terminal for details."
            )
        }), 500


# ============================================================
# 19. STUDENT UPDATE AND DELETE API
# ============================================================

@app.route(
    "/api/students/<student_id>",
    methods=["PUT", "DELETE"]
)
def student_record_api(student_id):

    try:

        with engine.begin() as conn:

            found = conn.execute(
                text("""
                    SELECT 1
                    FROM students
                    WHERE student_id = :student_id
                """),
                {
                    "student_id": student_id
                }
            ).first()

            if not found:

                return jsonify({
                    "error": "Student not found."
                }), 404

            # ------------------------------------------------
            # DELETE STUDENT
            # ------------------------------------------------

            if request.method == "DELETE":

                linked = {}

                for table in (
                    "assessments",
                    "attendance",
                    "course_activity"
                ):

                    linked[table] = int(
                        conn.execute(
                            text(
                                f"""
                                SELECT COUNT(*)
                                FROM {table}
                                WHERE student_id = :student_id
                                """
                            ),
                            {
                                "student_id": student_id
                            }
                        ).scalar_one()
                    )

                if any(linked.values()):

                    return jsonify({
                        "error": (
                            "This student has linked academic records. "
                            "Change the status to Withdrawn instead "
                            "of deleting, so history is preserved."
                        )
                    }), 409

                conn.execute(
                    text("""
                        DELETE FROM students
                        WHERE student_id = :student_id
                    """),
                    {
                        "student_id": student_id
                    }
                )

                success_message = (
                    f"Student {student_id} deleted."
                )

            # ------------------------------------------------
            # UPDATE STUDENT
            # ------------------------------------------------

            else:

                payload = request.get_json(
                    silent=True
                ) or {}

                student_name = _normalise_student_name(
                    payload.get(
                        "student_name",
                        payload.get("full_name", "")
                    )
                )

                cohort = str(
                    payload.get("cohort", "")
                ).strip()

                program = str(
                    payload.get("program", "")
                ).strip()

                status = str(
                    payload.get(
                        "enrollment_status",
                        "Active"
                    )
                ).strip().title()

                valid_statuses = {
                    "Active",
                    "On Leave",
                    "Graduated",
                    "Withdrawn"
                }

                if (
                    not cohort
                    or not program
                    or status not in valid_statuses
                ):

                    return jsonify({
                        "error": (
                            "Cohort, program and a valid "
                            "enrollment status are required."
                        )
                    }), 400

                conn.execute(
                    text("""
                        UPDATE students
                        SET
                            student_name = :student_name,
                            cohort = :cohort,
                            program = :program,
                            enrollment_status = :status
                        WHERE student_id = :student_id
                    """),
                    {
                        "student_id": student_id,
                        "student_name": student_name,
                        "cohort": cohort,
                        "program": program,
                        "status": status
                    }
                )

                success_message = (
                    f"Student {student_id} updated successfully."
                )

        # Transaction has committed.
        invalidate_dataset_cache()

        return jsonify({
            "message": success_message
        })

    except Exception:

        app.logger.exception(
            "Student update/delete failed"
        )

        return jsonify({
            "error": (
                "Database operation failed. "
                "Check the server terminal for details."
            )
        }), 500


# ============================================================
# 20. METADATA API
# ============================================================

@app.get("/api/metadata")
def metadata_api():

    students = read_query("""
        SELECT
            student_id,
            cohort,
            program
        FROM students
        WHERE lower(
            coalesce(enrollment_status, 'active')
        ) = 'active'
        ORDER BY student_id
    """)

    subjects = read_query("""
        SELECT
            subject_id,
            subject_name
        FROM subjects
        ORDER BY subject_name
    """)

    classes = (
        students[
            [
                "cohort",
                "program"
            ]
        ]
        .drop_duplicates()
        .sort_values(
            [
                "cohort",
                "program"
            ]
        )
        .to_dict(orient="records")
        if not students.empty
        else []
    )

    return jsonify({
        "students": _records(students),
        "subjects": _records(subjects),
        "classes": classes
    })


# ============================================================
# 21. ASSESSMENTS API
# ============================================================

@app.route(
    "/api/assessments",
    methods=["GET", "POST"]
)
def assessments_api():

    # --------------------------------------------------------
    # GET ASSESSMENTS
    # --------------------------------------------------------

    if request.method == "GET":

        date_filter = request.args.get(
            "date", ""
        ).strip()

        subject = request.args.get(
            "subject_id", ""
        ).strip()

        cohort = request.args.get(
            "cohort", ""
        ).strip()

        program = request.args.get(
            "program", ""
        ).strip()

        kind = request.args.get(
            "assessment_type", ""
        ).strip().title()

        if all([
            date_filter,
            subject,
            cohort,
            program,
            kind
        ]):

            frame = read_query(
                """
                SELECT
                    s.student_id,
                    s.program,
                    a.assessment_record_id,
                    a.score,
                    a.max_score,
                    a.score_percent
                FROM students s
                LEFT JOIN assessments a
                    ON a.student_id = s.student_id
                    AND a.subject_id = :subject
                    AND a.assessment_date = :date_filter
                    AND lower(a.assessment_type) = lower(:kind)
                WHERE
                    s.cohort = :cohort
                    AND s.program = :program
                    AND lower(
                        coalesce(s.enrollment_status, 'active')
                    ) = 'active'
                ORDER BY s.student_id
                """,
                {
                    "subject": subject,
                    "date_filter": date_filter,
                    "kind": kind,
                    "cohort": cohort,
                    "program": program
                }
            )

            return jsonify(
                _records(frame)
            )

        frame = read_query("""
            SELECT
                assessment_record_id,
                student_id,
                subject_id,
                assessment_type,
                score,
                max_score,
                assessment_date,
                score_percent
            FROM assessments
            ORDER BY assessment_date DESC
            LIMIT 1000
        """)

        return jsonify(
            _records(frame)
        )

    # --------------------------------------------------------
    # POST ASSESSMENT ROSTER
    # --------------------------------------------------------

    payload = request.get_json(
        silent=True
    ) or {}

    date_value = str(
        payload.get("date", "")
    ).strip()

    subject = str(
        payload.get("subject_id", "")
    ).strip().upper()

    cohort = str(
        payload.get("cohort", "")
    ).strip()

    program = str(
        payload.get("program", "")
    ).strip()

    kind = str(
        payload.get("assessment_type", "")
    ).strip().title()

    records = payload.get("records")

    try:

        date.fromisoformat(date_value)

        maximum = float(
            payload.get("max_score", 100)
        )

    except (ValueError, TypeError):

        return jsonify({
            "error": (
                "Enter a valid date and positive maximum score."
            )
        }), 400

    if (
        not all([subject, cohort, program])
        or kind not in {
            "Quiz",
            "Midterm",
            "Final"
        }
        or maximum <= 0
        or not isinstance(records, list)
        or not records
    ):

        return jsonify({
            "error": (
                "Date, class, subject, assessment type, "
                "maximum score and roster marks are required."
            )
        }), 400

    try:

        with engine.begin() as conn:

            validated_records = []

            # Validate the full roster before writing records.
            for item in records:

                if not isinstance(item, dict):

                    return jsonify({
                        "error": (
                            "Each assessment record must be an object."
                        )
                    }), 400

                sid = str(
                    item.get("student_id", "")
                ).strip().upper()

                try:

                    score = float(
                        item.get("score")
                    )

                except (TypeError, ValueError):

                    return jsonify({
                        "error": (
                            f"Enter a numeric score for "
                            f"{sid or 'the student'}."
                        )
                    }), 400

                if (
                    not sid
                    or score < 0
                    or score > maximum
                ):

                    return jsonify({
                        "error": (
                            f"Scores must be between 0 and "
                            f"{maximum:g}. Check "
                            f"{sid or 'the student'}."
                        )
                    }), 400

                active = conn.execute(
                    text("""
                        SELECT 1
                        FROM students
                        WHERE
                            student_id = :sid
                            AND cohort = :cohort
                            AND program = :program
                            AND lower(
                                coalesce(enrollment_status, 'active')
                            ) = 'active'
                    """),
                    {
                        "sid": sid,
                        "cohort": cohort,
                        "program": program
                    }
                ).first()

                if not active:

                    return jsonify({
                        "error": (
                            f"{sid} is not in the selected active class."
                        )
                    }), 400

                validated_records.append({
                    "student_id": sid,
                    "score": score
                })

            # ------------------------------------------------
            # WRITE VALIDATED ASSESSMENT RECORDS
            # ------------------------------------------------

            for item in validated_records:

                sid = item["student_id"]

                score = item["score"]

                existing = conn.execute(
                    text("""
                        SELECT assessment_record_id
                        FROM assessments
                        WHERE
                            student_id = :sid
                            AND subject_id = :subject
                            AND assessment_date = :date_value
                            AND lower(assessment_type) = lower(:kind)
                        ORDER BY assessment_record_id
                        LIMIT 1
                    """),
                    {
                        "sid": sid,
                        "subject": subject,
                        "date_value": date_value,
                        "kind": kind
                    }
                ).first()

                pct = round(
                    score / maximum * 100,
                    2
                )

                if existing:

                    conn.execute(
                        text("""
                            UPDATE assessments
                            SET
                                score = :score,
                                max_score = :maximum,
                                score_percent = :pct,
                                score_valid = :valid
                            WHERE assessment_record_id = :record_id
                        """),
                        {
                            "score": score,
                            "maximum": maximum,
                            "pct": pct,
                            "valid": True,
                            "record_id": existing[0]
                        }
                    )

                else:

                    record_id = (
                        "ASM"
                        + uuid.uuid4().hex[:18].upper()
                    )

                    conn.execute(
                        text("""
                            INSERT INTO assessments (
                                assessment_record_id,
                                student_id,
                                subject_id,
                                assessment_type,
                                score,
                                max_score,
                                assessment_date,
                                score_percent,
                                score_valid
                            )
                            VALUES (
                                :record_id,
                                :sid,
                                :subject,
                                :kind,
                                :score,
                                :maximum,
                                :date_value,
                                :pct,
                                :valid
                            )
                        """),
                        {
                            "record_id": record_id,
                            "sid": sid,
                            "subject": subject,
                            "kind": kind,
                            "score": score,
                            "maximum": maximum,
                            "date_value": date_value,
                            "pct": pct,
                            "valid": True
                        }
                    )

        # Invalidate cached data after the transaction commits.
        invalidate_dataset_cache()

        return jsonify({
            "message": (
                f"{kind} marks saved for "
                f"{len(validated_records)} students."
            )
        })

    except Exception:

        app.logger.exception(
            "Assessment roster save failed"
        )

        return jsonify({
            "error": (
                "Could not save marks. Check the selected "
                "class, subject and server terminal."
            )
        }), 400


# ============================================================
# 22. ATTENDANCE API
# ============================================================

@app.route(
    "/api/attendance",
    methods=["GET", "POST"]
)
def attendance_api():

    # --------------------------------------------------------
    # GET ATTENDANCE
    # --------------------------------------------------------

    if request.method == "GET":

        date_filter = request.args.get(
            "date", ""
        ).strip()

        subject = request.args.get(
            "subject_id", ""
        ).strip()

        cohort = request.args.get(
            "cohort", ""
        ).strip()

        program = request.args.get(
            "program", ""
        ).strip()

        if not all([
            date_filter,
            subject,
            cohort,
            program
        ]):

            return jsonify({
                "error": (
                    "Date, subject, cohort and program are required."
                )
            }), 400

        frame = read_query(
            """
            SELECT
                s.student_id,
                s.cohort,
                s.program,
                a.attendance_record_id,
                a.attended_sessions
            FROM students s
            LEFT JOIN attendance a
                ON a.student_id = s.student_id
                AND a.subject_id = :subject
                AND a.session_date = :date_filter
            WHERE
                s.cohort = :cohort
                AND s.program = :program
                AND lower(
                    coalesce(s.enrollment_status, 'active')
                ) = 'active'
            ORDER BY s.student_id
            """,
            {
                "subject": subject,
                "date_filter": date_filter,
                "cohort": cohort,
                "program": program
            }
        )

        return jsonify(
            _records(frame)
        )

    # --------------------------------------------------------
    # POST DAILY ATTENDANCE
    # --------------------------------------------------------

    payload = request.get_json(
        silent=True
    ) or {}

    date_value = str(
        payload.get("date", "")
    ).strip()

    subject = str(
        payload.get("subject_id", "")
    ).strip().upper()

    cohort = str(
        payload.get("cohort", "")
    ).strip()

    program = str(
        payload.get("program", "")
    ).strip()

    records = payload.get("records")

    try:

        parsed_date = date.fromisoformat(
            date_value
        )

    except ValueError:

        return jsonify({
            "error": "Date must use YYYY-MM-DD format."
        }), 400

    if (
        not all([subject, cohort, program])
        or not isinstance(records, list)
        or not records
    ):

        return jsonify({
            "error": (
                "Date, class, subject and at least "
                "one attendance entry are required."
            )
        }), 400

    week_value = (
        f"{parsed_date.year}-W"
        f"{parsed_date.isocalendar().week:02d}"
    )

    try:

        with engine.begin() as conn:

            validated_records = []

            # Validate the full attendance roster first.
            for item in records:

                if not isinstance(item, dict):

                    return jsonify({
                        "error": (
                            "Each attendance record must be an object."
                        )
                    }), 400

                sid = str(
                    item.get("student_id", "")
                ).strip().upper()

                status = str(
                    item.get("status", "")
                ).strip().lower()

                if (
                    not sid
                    or status not in {
                        "present",
                        "absent"
                    }
                ):

                    return jsonify({
                        "error": (
                            "Every student needs a valid "
                            "Present or Absent value."
                        )
                    }), 400

                active = conn.execute(
                    text("""
                        SELECT 1
                        FROM students
                        WHERE
                            student_id = :sid
                            AND cohort = :cohort
                            AND program = :program
                            AND lower(
                                coalesce(enrollment_status, 'active')
                            ) = 'active'
                    """),
                    {
                        "sid": sid,
                        "cohort": cohort,
                        "program": program
                    }
                ).first()

                if not active:

                    return jsonify({
                        "error": (
                            f"{sid} is not in the selected active class."
                        )
                    }), 400

                validated_records.append({
                    "student_id": sid,
                    "status": status
                })

            # ------------------------------------------------
            # SAVE VALIDATED ATTENDANCE
            # ------------------------------------------------

            for item in validated_records:

                sid = item["student_id"]

                attended = (
                    1
                    if item["status"] == "present"
                    else 0
                )

                existing = conn.execute(
                    text("""
                        SELECT attendance_record_id
                        FROM attendance
                        WHERE
                            student_id = :sid
                            AND subject_id = :subject
                            AND session_date = :date_value
                    """),
                    {
                        "sid": sid,
                        "subject": subject,
                        "date_value": date_value
                    }
                ).first()

                if existing:

                    conn.execute(
                        text("""
                            UPDATE attendance
                            SET
                                week = :week,
                                scheduled_sessions = 1,
                                attended_sessions = :attended,
                                attendance_valid = :valid
                            WHERE attendance_record_id = :record_id
                        """),
                        {
                            "week": week_value,
                            "attended": attended,
                            "valid": True,
                            "record_id": existing[0]
                        }
                    )

                else:

                    record_id = (
                        "AT"
                        + uuid.uuid4().hex[:18].upper()
                    )

                    conn.execute(
                        text("""
                            INSERT INTO attendance (
                                attendance_record_id,
                                student_id,
                                subject_id,
                                week,
                                scheduled_sessions,
                                attended_sessions,
                                attendance_valid,
                                session_date
                            )
                            VALUES (
                                :record_id,
                                :sid,
                                :subject,
                                :week,
                                1,
                                :attended,
                                :valid,
                                :date_value
                            )
                        """),
                        {
                            "record_id": record_id,
                            "sid": sid,
                            "subject": subject,
                            "week": week_value,
                            "attended": attended,
                            "valid": True,
                            "date_value": date_value
                        }
                    )

        # Invalidate cached data after the transaction commits.
        invalidate_dataset_cache()

        return jsonify({
            "message": (
                f"Attendance saved for "
                f"{len(validated_records)} students. "
                "Saved entries can be reopened and edited."
            )
        })

    except Exception:

        app.logger.exception(
            "Daily attendance save failed"
        )

        return jsonify({
            "error": (
                "Could not save attendance. Check the selected "
                "subject and server terminal."
            )
        }), 400


# ============================================================
# 23. ATTENDANCE CALENDAR API
# ============================================================

@app.get("/api/attendance/calendar")
def attendance_calendar_api():

    cohort = request.args.get(
        "cohort", ""
    ).strip()

    program = request.args.get(
        "program", ""
    ).strip()

    subject = request.args.get(
        "subject_id", ""
    ).strip()

    year = request.args.get(
        "year", ""
    ).strip()

    month = request.args.get(
        "month", ""
    ).strip()

    if not all([
        cohort,
        program,
        subject,
        year,
        month
    ]):

        return jsonify({
            "error": (
                "Class, subject, year and month are required."
            )
        }), 400

    try:

        year_int = int(year)

        month_int = int(month)

        start = date(
            year_int,
            month_int,
            1
        )

        end = date(
            year_int + (month_int == 12),
            (month_int % 12) + 1,
            1
        )

    except (ValueError, TypeError):

        return jsonify({
            "error": "Invalid calendar month."
        }), 400

    frame = read_query(
        """
        SELECT
            a.session_date AS attendance_date,

            COUNT(*) AS marked_students,

            SUM(
                CASE
                    WHEN a.attended_sessions > 0
                    THEN 1
                    ELSE 0
                END
            ) AS present_count,

            SUM(
                CASE
                    WHEN a.attended_sessions = 0
                    THEN 1
                    ELSE 0
                END
            ) AS absent_count

        FROM attendance a

        JOIN students s
            ON s.student_id = a.student_id

        WHERE
            a.session_date >= :start
            AND a.session_date < :end
            AND a.subject_id = :subject
            AND s.cohort = :cohort
            AND s.program = :program

        GROUP BY a.session_date

        ORDER BY a.session_date
        """,
        {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "subject": subject,
            "cohort": cohort,
            "program": program
        }
    )

    if not frame.empty:

        frame["attendance_date"] = (
            frame["attendance_date"]
            .astype(str)
            .str[:10]
        )

    return jsonify(
        _records(frame)
    )


# ============================================================
# 24. INDIVIDUAL STUDENT PERFORMANCE API
# ============================================================

@app.get("/api/student/<student_id>/performance")
def student_performance(student_id):

    # --------------------------------------------------------
    # STUDENT PROFILE
    # --------------------------------------------------------

    student = read_query(
        """
        SELECT
            student_id,

            COALESCE(
                NULLIF(BTRIM(student_name), ''),
                'Name not provided'
            ) AS student_name,

            cohort,
            program,
            enrollment_status

        FROM students

        WHERE student_id = :sid
        """,
        {
            "sid": student_id
        }
    )

    if student.empty:

        return jsonify({
            "error": "Student not found."
        }), 404

    # --------------------------------------------------------
    # STUDENT ASSESSMENTS
    # --------------------------------------------------------

    marks = read_query(
        """
        SELECT
            a.assessment_date,
            a.subject_id,

            COALESCE(
                sb.subject_name,
                a.subject_id
            ) AS subject_name,

            a.assessment_type,
            a.score,
            a.max_score,
            a.score_percent

        FROM assessments a

        LEFT JOIN subjects sb
            ON sb.subject_id = a.subject_id

        WHERE
            a.student_id = :sid
            AND COALESCE(a.score_valid, TRUE) = TRUE

        ORDER BY
            a.assessment_date,
            a.subject_id,
            a.assessment_type
        """,
        {
            "sid": student_id
        }
    )

    # --------------------------------------------------------
    # STUDENT ATTENDANCE
    # --------------------------------------------------------

    attendance = read_query(
        """
        SELECT
            a.session_date,
            a.week,
            a.subject_id,

            COALESCE(
                sb.subject_name,
                a.subject_id
            ) AS subject_name,

            a.scheduled_sessions,
            a.attended_sessions

        FROM attendance a

        LEFT JOIN subjects sb
            ON sb.subject_id = a.subject_id

        WHERE
            a.student_id = :sid
            AND COALESCE(a.attendance_valid, TRUE) = TRUE

        ORDER BY
            a.session_date,
            a.week
        """,
        {
            "sid": student_id
        }
    )

    # --------------------------------------------------------
    # STUDENT COURSE ACTIVITY
    # --------------------------------------------------------

    activity = read_query(
        """
        SELECT
            subject_id,
            resources_viewed,
            assignments_submitted,
            discussion_posts

        FROM course_activity

        WHERE
            student_id = :sid
            AND COALESCE(activity_valid, TRUE) = TRUE

        ORDER BY subject_id
        """,
        {
            "sid": student_id
        }
    )

    # --------------------------------------------------------
    # STUDENT METRICS
    # --------------------------------------------------------

    if not marks.empty:

        marks["score_percent"] = pd.to_numeric(
            marks["score_percent"],
            errors="coerce"
        )

        marks = marks.dropna(
            subset=["score_percent"]
        )

    attended = float(
        pd.to_numeric(
            attendance.get(
                "attended_sessions",
                pd.Series(dtype=float)
            ),
            errors="coerce"
        ).fillna(0).sum()
    )

    scheduled = float(
        pd.to_numeric(
            attendance.get(
                "scheduled_sessions",
                pd.Series(dtype=float)
            ),
            errors="coerce"
        ).fillna(0).sum()
    )

    average = (
        float(marks["score_percent"].mean())
        if not marks.empty
        else None
    )

    activity_columns = [
        "resources_viewed",
        "assignments_submitted",
        "discussion_posts"
    ]

    activity_total = sum(
        float(
            pd.to_numeric(
                activity.get(
                    column,
                    pd.Series(dtype=float)
                ),
                errors="coerce"
            ).fillna(0).sum()
        )
        for column in activity_columns
    )

    return jsonify({

        "student": _records(student)[0],

        "assessments": _records(marks),

        "attendance": _records(attendance),

        "activity": _records(activity),

        "metrics": {

            "average_score": (
                round(average, 1)
                if average is not None
                else None
            ),

            "attendance_rate": (
                round(
                    attended / scheduled * 100,
                    1
                )
                if scheduled
                else None
            ),

            "activity_events": int(activity_total),

            "subjects_assessed": (
                int(marks["subject_id"].nunique())
                if not marks.empty
                else 0
            )

        }

    })


# ============================================================
# 25. DOWNLOAD CLEANED DATASETS
# ============================================================

@app.route("/download/<filename>")
def download(filename):

    allowed = {
        "students_clean.csv",
        "subjects_clean.csv",
        "assessments_clean.csv",
        "attendance_clean.csv",
        "course_activity_clean.csv"
    }

    if filename not in allowed:
        abort(404)

    path = DATA / filename

    if not path.exists():
        abort(404)

    return send_file(
        path,
        as_attachment=True
    )


# ============================================================
# 26. GLOBAL ERROR HANDLER
# ============================================================

@app.errorhandler(Exception)
def handle_unexpected_error(error):

    # Preserve normal HTTP errors like 404 and 405.
    if isinstance(error, HTTPException):
        return error

    app.logger.exception(
        "Unhandled application error"
    )

    if request.path.startswith("/api/"):

        return jsonify({
            "error": (
                "The server could not complete this request. "
                "Check the server logs for details."
            )
        }), 500

    return (
        "An unexpected server error occurred.",
        500
    )


# ============================================================
# 27. SECURITY HEADERS
# ============================================================

@app.after_request
def security_headers(response):

    response.headers.setdefault(
        "X-Content-Type-Options",
        "nosniff"
    )

    response.headers.setdefault(
        "X-Frame-Options",
        "SAMEORIGIN"
    )

    response.headers.setdefault(
        "Referrer-Policy",
        "strict-origin-when-cross-origin"
    )

    response.headers.setdefault(
        "Cache-Control",
        "no-store"
    )

    return response


# ============================================================
# 28. RUN FLASK APPLICATION
# ============================================================

if __name__ == "__main__":

    debug = (
        os.getenv("FLASK_DEBUG", "0").strip() == "1"
    )

    app.run(
        host="127.0.0.1",
        port=int(os.getenv("PORT", "5000")),
        debug=debug
    )