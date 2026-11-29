-- Core tables shared by every feature. Each feature adds its own NN_<name>.sql file in this folder.

CREATE TABLE IF NOT EXISTS courses (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS subjects (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    credit_hours INTEGER NOT NULL CHECK (credit_hours BETWEEN 1 AND 10),
    course_code TEXT NOT NULL REFERENCES courses (code)
);

CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_no TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT,
    date_of_birth TEXT NOT NULL,
    course_code TEXT NOT NULL REFERENCES courses (code),
    intake TEXT,
    address TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Demo data so every feature has something to work with after a fresh deploy (SQLite resets on redeploy).
INSERT OR IGNORE INTO courses (code, name) VALUES
    ('CS', 'BSc (Hons) Computer Science'),
    ('SE', 'BSc (Hons) Software Engineering'),
    ('IT', 'BSc (Hons) Information Technology');

INSERT OR IGNORE INTO subjects (code, name, credit_hours, course_code) VALUES
    ('CS101', 'Programming Fundamentals', 4, 'CS'),
    ('CS201', 'Data Structures and Algorithms', 4, 'CS'),
    ('CS301', 'Artificial Intelligence', 4, 'CS'),
    ('SE101', 'Introduction to Software Engineering', 4, 'SE'),
    ('SE201', 'Software Testing', 4, 'SE'),
    ('SE301', 'DevOps', 4, 'SE'),
    ('SE302', 'Software Architecture', 4, 'SE'),
    ('IT101', 'Computer Networks', 4, 'IT'),
    ('IT201', 'Database Systems', 4, 'IT'),
    ('IT301', 'Cloud Infrastructure', 4, 'IT');

INSERT OR IGNORE INTO students (student_no, full_name, email, phone, date_of_birth, course_code, intake, address) VALUES
    ('TP070001', 'Nur Aisyah Binti Ahmad', 'tp070001@mail.abc.edu.my', '0123456789', '2004-03-14', 'SE', '2024-09', 'Bukit Jalil, Kuala Lumpur'),
    ('TP070002', 'Daniel Lim Wei Jie', 'tp070002@mail.abc.edu.my', '0167788990', '2003-11-02', 'CS', '2024-09', 'Puchong, Selangor'),
    ('TP070003', 'Priya Ramasamy', 'tp070003@mail.abc.edu.my', '0198877665', '2004-07-21', 'IT', '2025-01', 'Cheras, Kuala Lumpur'),
    ('TP070004', 'Muhammad Hafiz Bin Rosli', 'tp070004@mail.abc.edu.my', '0134455667', '2003-09-30', 'SE', '2024-09', 'Shah Alam, Selangor'),
    ('TP070005', 'Chloe Tan Mei Ling', 'tp070005@mail.abc.edu.my', '0172233445', '2004-01-18', 'CS', '2025-01', 'Petaling Jaya, Selangor'),
    ('TP070006', 'Arjun Nair', 'tp070006@mail.abc.edu.my', '0189900112', '2004-12-05', 'IT', '2024-09', 'Seri Kembangan, Selangor');
