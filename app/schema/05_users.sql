-- Login accounts and failed login attempts (used to slow down password guessing).
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'lecturer', 'student')),
    full_name TEXT NOT NULL,
    student_id INTEGER UNIQUE REFERENCES students (id) ON DELETE CASCADE,
    session_key TEXT NOT NULL,
    CHECK ((role = 'student') = (student_id IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS login_attempts (
    username TEXT NOT NULL,
    ip TEXT NOT NULL,
    attempted_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_login_attempts ON login_attempts (username, ip, attempted_at);
