-- Academic Insights schema. Safe to run repeatedly; creates missing tables only.
CREATE TABLE IF NOT EXISTS students (
    student_id VARCHAR(30) PRIMARY KEY,
    student_name VARCHAR(120),
    cohort VARCHAR(40) NOT NULL,
    program VARCHAR(120) NOT NULL,
    enrollment_status VARCHAR(20) NOT NULL DEFAULT 'Active'
);
CREATE TABLE IF NOT EXISTS subjects (
    subject_id VARCHAR(30) PRIMARY KEY,
    subject_name VARCHAR(160) NOT NULL,
    pass_mark_percent NUMERIC(5,2) NOT NULL DEFAULT 40,
    term VARCHAR(40)
);
CREATE TABLE IF NOT EXISTS assessments (
    assessment_record_id VARCHAR(50) PRIMARY KEY,
    student_id VARCHAR(30) NOT NULL REFERENCES students(student_id),
    subject_id VARCHAR(30) NOT NULL REFERENCES subjects(subject_id),
    assessment_type VARCHAR(30) NOT NULL,
    score NUMERIC(9,2), max_score NUMERIC(9,2), assessment_date DATE,
    score_percent NUMERIC(7,2), score_valid BOOLEAN DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS attendance (
    attendance_record_id VARCHAR(50) PRIMARY KEY,
    student_id VARCHAR(30) NOT NULL REFERENCES students(student_id),
    subject_id VARCHAR(30) NOT NULL REFERENCES subjects(subject_id),
    week VARCHAR(20), scheduled_sessions INTEGER, attended_sessions INTEGER,
    attendance_valid BOOLEAN DEFAULT TRUE, session_date DATE
);
CREATE TABLE IF NOT EXISTS course_activity (
    activity_record_id VARCHAR(50) PRIMARY KEY,
    student_id VARCHAR(30) NOT NULL REFERENCES students(student_id),
    subject_id VARCHAR(30) NOT NULL REFERENCES subjects(subject_id),
    resources_viewed INTEGER DEFAULT 0,
    assignments_submitted INTEGER DEFAULT 0,
    discussion_posts INTEGER DEFAULT 0,
    activity_valid BOOLEAN DEFAULT TRUE
);

CREATE INDEX IF NOT EXISTS idx_assessments_student_type ON assessments(student_id, assessment_type);
CREATE INDEX IF NOT EXISTS idx_assessments_subject ON assessments(subject_id);
CREATE INDEX IF NOT EXISTS idx_attendance_student_week ON attendance(student_id, week);
CREATE INDEX IF NOT EXISTS idx_activity_student_subject ON course_activity(student_id, subject_id);
CREATE INDEX IF NOT EXISTS idx_students_status ON students(enrollment_status);
CREATE INDEX IF NOT EXISTS idx_attendance_session_date ON attendance(session_date, subject_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_student_subject_date
    ON attendance(student_id, subject_id, session_date) WHERE session_date IS NOT NULL;
