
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

        connection.commit()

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

def create_user(full_name, email, password_hash, role):
    """
    Insert a new user into the database.
    """

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO users (
                full_name,
                email,
                password_hash,
                role
            )
            VALUES (?, ?, ?, ?)
        """, (
            full_name.strip(),
            email.strip().lower(),
            password_hash,
            role.lower()
        ))

        connection.commit()

        return cursor.lastrowid

    finally:
        connection.close()
