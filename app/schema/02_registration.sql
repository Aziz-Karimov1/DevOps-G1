-- Subject registration (Iftiak): which student is registered for which subject in which semester.
CREATE TABLE IF NOT EXISTS enrolments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students (id) ON DELETE CASCADE,
    subject_code TEXT NOT NULL REFERENCES subjects (code),
    semester TEXT NOT NULL,
    registered_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (student_id, subject_code, semester)
);
