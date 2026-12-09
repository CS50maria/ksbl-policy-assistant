
import json
import sqlite3
from pathlib import Path


# ---------------- DATABASE CONFIGURATION ----------------

# Locate the project root directory
BASE_DIR = Path(__file__).resolve().parents[2]

# Store database inside the data folder
DATA_DIR = BASE_DIR / "data"
DATABASE_PATH = DATA_DIR / "users.db"


# ---------------- DATABASE CONNECTION ----------------

def get_connection():
    """
    Establish a connection to the SQLite database.
    """

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    connection.execute("PRAGMA foreign_keys = ON")

    return connection


# ---------------- INITIALIZE DATABASE ----------------

def initialize_database():
    """
    Create the users table if it does not already exist.
    """

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL
                    CHECK (role IN ('student', 'faculty', 'admin')),
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # One row per question, for monitoring and feedback
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS chat_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                user_id INTEGER,
                role TEXT NOT NULL,
                question TEXT NOT NULL,
                answered INTEGER NOT NULL,
                latency_ms INTEGER NOT NULL,
                sources TEXT,
                model TEXT,
                error TEXT,
                feedback INTEGER,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            )
        """)

        # Saved conversations (chat history), one per chat in the sidebar
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)

        # One row per question and its answer. The row is added when the
        # question arrives, so the order stays right even if a later
        # question is answered first; the answer is filled in afterwards.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversation_turns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                question TEXT NOT NULL,
                answer TEXT,
                sources TEXT,
                log_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id)
                    ON DELETE CASCADE
            )
        """)

        # Faculty sign-ups wait for an admin to approve them (added later,
        # so older databases get the column here)
        columns = [row["name"] for row in cursor.execute("PRAGMA table_info(users)")]
        if "pending_approval" not in columns:
            cursor.execute(
                "ALTER TABLE users ADD COLUMN pending_approval INTEGER NOT NULL DEFAULT 0"
            )

        connection.commit()

    finally:
        connection.close()


def delete_old_chat_logs(days):
    """Log retention: remove monitoring rows older than this many days."""

    connection = get_connection()

    try:
        cursor = connection.execute(
            "DELETE FROM chat_logs WHERE created_at < datetime('now', ?)",
            (f"-{int(days)} days",)
        )
        connection.commit()

        return cursor.rowcount

    finally:
        connection.close()


# ---------------- GET USER ----------------

def get_user_by_email(email):
    """
    Retrieve a user using their email address.
    """

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            "SELECT * FROM users WHERE email = ?",
            (email.strip().lower(),)
        )

        return cursor.fetchone()

    finally:
        connection.close()


# ---------------- CREATE USER ----------------

def create_user(full_name, email, password_hash, role, pending_approval=False):
    """
    Insert a new user into the database. A pending user cannot log in
    until an admin approves (activates) the account.
    """

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO users (
                full_name,
                email,
                password_hash,
                role,
                is_active,
                pending_approval
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            full_name.strip(),
            email.strip().lower(),
            password_hash,
            role.lower(),
            0 if pending_approval else 1,
            1 if pending_approval else 0
        ))

        connection.commit()

        return cursor.lastrowid

    finally:
        connection.close()


# ---------------- USER MANAGEMENT ----------------

def list_users():

    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT id, full_name, email, role, is_active, pending_approval,
                   created_at
            FROM users ORDER BY pending_approval DESC, role, full_name
        """).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def set_user_active(user_id, is_active):
    """Returns the number of users changed (0 if the id does not exist).
    Activating a pending account also approves it."""

    connection = get_connection()

    try:
        cursor = connection.execute(
            "UPDATE users SET is_active = ?, pending_approval = 0 WHERE id = ?",
            (1 if is_active else 0, user_id)
        )
        connection.commit()

        return cursor.rowcount

    finally:
        connection.close()


def get_user_by_id(user_id):

    connection = get_connection()

    try:
        return connection.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()

    finally:
        connection.close()


# ---------------- CHAT LOGS (MONITORING) ----------------

def log_chat(user_id, role, question, answered, latency_ms,
             sources="", model="", error=None):

    connection = get_connection()

    try:
        cursor = connection.execute("""
            INSERT INTO chat_logs
                (user_id, role, question, answered, latency_ms,
                 sources, model, error)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (user_id, role, question[:1000], 1 if answered else 0,
              int(latency_ms), sources, model, error))
        connection.commit()

        return cursor.lastrowid

    finally:
        connection.close()


def set_chat_feedback(log_id, user_id, rating):
    """rating: 1 = helpful, -1 = not helpful. Users rate only their own answers."""

    connection = get_connection()

    try:
        cursor = connection.execute(
            "UPDATE chat_logs SET feedback = ? WHERE id = ? AND user_id = ?",
            (rating, log_id, user_id)
        )
        connection.commit()

        return cursor.rowcount

    finally:
        connection.close()


def chat_activity(days=30, limit=50):
    """Numbers and recent questions for the admin Activity tab."""

    connection = get_connection()
    since = f"-{int(days)} days"

    try:
        totals = dict(connection.execute("""
            SELECT
                COUNT(*) AS questions,
                COALESCE(SUM(answered), 0) AS answered,
                COALESCE(SUM(CASE WHEN error IS NOT NULL THEN 1 ELSE 0 END), 0) AS errors,
                COALESCE(SUM(CASE WHEN feedback = 1 THEN 1 ELSE 0 END), 0) AS helpful,
                COALESCE(SUM(CASE WHEN feedback = -1 THEN 1 ELSE 0 END), 0) AS not_helpful,
                CAST(COALESCE(AVG(latency_ms), 0) AS INTEGER) AS avg_latency_ms,
                COALESCE(MAX(latency_ms), 0) AS max_latency_ms
            FROM chat_logs WHERE created_at >= datetime('now', ?)
        """, (since,)).fetchone())

        by_role = [dict(r) for r in connection.execute("""
            SELECT role, COUNT(*) AS questions FROM chat_logs
            WHERE created_at >= datetime('now', ?) GROUP BY role
        """, (since,)).fetchall()]

        per_day = [dict(r) for r in connection.execute("""
            SELECT date(created_at) AS day, COUNT(*) AS questions,
                   SUM(answered) AS answered
            FROM chat_logs WHERE created_at >= datetime('now', ?)
            GROUP BY day ORDER BY day
        """, (since,)).fetchall()]

        unanswered = [dict(r) for r in connection.execute("""
            SELECT created_at, role, question FROM chat_logs
            WHERE answered = 0 AND error IS NULL
              AND created_at >= datetime('now', ?)
            ORDER BY id DESC LIMIT ?
        """, (since, limit)).fetchall()]

        disliked = [dict(r) for r in connection.execute("""
            SELECT created_at, role, question FROM chat_logs
            WHERE feedback = -1 AND created_at >= datetime('now', ?)
            ORDER BY id DESC LIMIT ?
        """, (since, limit)).fetchall()]

        recent = [dict(r) for r in connection.execute("""
            SELECT created_at, role, question, answered, latency_ms,
                   feedback, error
            FROM chat_logs ORDER BY id DESC LIMIT ?
        """, (limit,)).fetchall()]

        return {
            "days": days,
            "totals": totals,
            "by_role": by_role,
            "per_day": per_day,
            "unanswered": unanswered,
            "not_helpful": disliked,
            "recent": recent
        }

    finally:
        connection.close()


# ---------------- CONVERSATIONS (CHAT HISTORY) ----------------
# Every function takes the user id, so a user can only ever reach their
# own conversations.

def create_conversation(user_id, title):

    connection = get_connection()

    try:
        cursor = connection.execute(
            "INSERT INTO conversations (user_id, title) VALUES (?, ?)",
            (user_id, title.strip()[:80] or "New chat")
        )
        connection.commit()

        return cursor.lastrowid

    finally:
        connection.close()


def list_conversations(user_id, limit=50):

    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT id, title, created_at, updated_at FROM conversations c
            WHERE user_id = ?
              -- a chat whose first question failed has nothing to show
              AND EXISTS (SELECT 1 FROM conversation_turns t
                          WHERE t.conversation_id = c.id)
            ORDER BY updated_at DESC, id DESC LIMIT ?
        """, (user_id, limit)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def conversation_belongs_to(conversation_id, user_id):

    connection = get_connection()

    try:
        return connection.execute(
            "SELECT 1 FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id)
        ).fetchone() is not None

    finally:
        connection.close()


def get_conversation_turns(conversation_id, user_id):
    """Answered questions in order, or None if not this user's chat."""

    if not conversation_belongs_to(conversation_id, user_id):
        return None

    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT t.question, t.answer, t.sources, t.log_id, l.feedback
            FROM conversation_turns t
            LEFT JOIN chat_logs l ON l.id = t.log_id
            WHERE t.conversation_id = ? AND t.answer IS NOT NULL ORDER BY t.id
        """, (conversation_id,)).fetchall()

        return [
            {
                "question": row["question"],
                "answer": row["answer"],
                "sources": json.loads(row["sources"] or "[]"),
                "log_id": row["log_id"],
                "feedback": row["feedback"]
            }
            for row in rows
        ]

    finally:
        connection.close()


def start_turn(conversation_id, question):

    connection = get_connection()

    try:
        cursor = connection.execute(
            "INSERT INTO conversation_turns (conversation_id, question) VALUES (?, ?)",
            (conversation_id, question)
        )
        connection.execute(
            "UPDATE conversations SET updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (conversation_id,)
        )
        connection.commit()

        return cursor.lastrowid

    finally:
        connection.close()


def finish_turn(turn_id, answer, sources, log_id):

    connection = get_connection()

    try:
        connection.execute(
            "UPDATE conversation_turns SET answer = ?, sources = ?, log_id = ? WHERE id = ?",
            (answer, json.dumps(sources), log_id, turn_id)
        )
        connection.commit()

    finally:
        connection.close()


def discard_turn(turn_id):
    """The question failed: don't keep it in the history."""

    connection = get_connection()

    try:
        connection.execute("DELETE FROM conversation_turns WHERE id = ?", (turn_id,))
        connection.commit()

    finally:
        connection.close()


def delete_conversation(conversation_id, user_id):

    connection = get_connection()

    try:
        cursor = connection.execute(
            "DELETE FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id)
        )
        connection.commit()

        return cursor.rowcount

    finally:
        connection.close()
