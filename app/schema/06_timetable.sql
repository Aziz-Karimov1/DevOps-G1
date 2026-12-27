-- Class and timetable management (Aziz): one row per weekly class. Times are minutes after midnight.
CREATE TABLE IF NOT EXISTS rooms (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    capacity INTEGER NOT NULL CHECK (capacity > 0)
);

CREATE TABLE IF NOT EXISTS lecturers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS classes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_code TEXT NOT NULL REFERENCES subjects (code),
    kind TEXT NOT NULL CHECK (kind IN ('Lecture', 'Tutorial', 'Lab')),
    room_code TEXT NOT NULL REFERENCES rooms (code),
    lecturer_id INTEGER NOT NULL REFERENCES lecturers (id),
    weekday INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 4),
    start_min INTEGER NOT NULL,
    end_min INTEGER NOT NULL,
    CHECK (end_min > start_min)
);
CREATE INDEX IF NOT EXISTS idx_classes_time ON classes (weekday, start_min);

INSERT OR IGNORE INTO rooms (code, name, capacity) VALUES
    ('LT1', 'Lecture Theatre 1', 120),
    ('LT2', 'Lecture Theatre 2', 80),
    ('R201', 'Classroom 201', 30),
    ('R202', 'Classroom 202', 30),
    ('LAB1', 'Computer Lab 1', 25),
    ('M01', 'Meeting Room', 5);

INSERT OR IGNORE INTO lecturers (full_name) VALUES
    ('Mr. Lee Kim Seng'), ('Dr. Aminah Yusof'), ('Ms. Grace Fernandez'),
    ('Dr. Rajesh Menon'), ('Mr. Hafizuddin Rahim');
