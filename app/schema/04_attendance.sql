-- Attendance records (Raghd): one row per student, subject and class date.
CREATE TABLE IF NOT EXISTS attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students (id) ON DELETE CASCADE,
    subject_code TEXT NOT NULL REFERENCES subjects (code),
    class_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('present', 'late', 'absent')),
    recorded_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (student_id, subject_code, class_date)
);
