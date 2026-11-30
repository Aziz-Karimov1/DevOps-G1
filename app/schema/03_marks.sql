-- Lecturer mark submission and examination results (Amal).
CREATE TABLE IF NOT EXISTS marks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students (id) ON DELETE CASCADE,
    subject_code TEXT NOT NULL REFERENCES subjects (code),
    coursework REAL NOT NULL CHECK (coursework BETWEEN 0 AND 100),
    exam REAL NOT NULL CHECK (exam BETWEEN 0 AND 100),
    total REAL NOT NULL,
    grade TEXT NOT NULL,
    lecturer TEXT NOT NULL,
    submitted_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (student_id, subject_code)
);
