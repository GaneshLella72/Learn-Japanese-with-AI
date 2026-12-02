
import sqlite3
from pathlib import Path


# =====================================================
# DATABASE SETTINGS
# =====================================================

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "nihongo_users.db"


# =====================================================
# DATABASE CONNECTION
# =====================================================

def get_connection():
    return sqlite3.connect(
        str(DB_PATH),
        timeout=30
    )


# =====================================================
# INITIALIZE DATABASE
# =====================================================

def initialize_database():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                email TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                hiragana TEXT NOT NULL,
                katakana TEXT NOT NULL,
                level TEXT NOT NULL,
                explanation_language TEXT DEFAULT 'English'
            )
        """)
        conn.commit()


# =====================================================
# GET STUDENT PROFILE
# =====================================================

def get_profile(email):
    if not email:
        return None

    email = str(email).strip().lower()

    with get_connection() as conn:
        conn.row_factory = sqlite3.Row

        row = conn.execute(
            """
            SELECT
                email,
                name,
                hiragana,
                katakana,
                level,
                explanation_language
            FROM users
            WHERE email = ?
            """,
            (email,)
        ).fetchone()

    return dict(row) if row else None


# =====================================================
# SAVE STUDENT PROFILE
# =====================================================

def save_profile(profile):
    if not isinstance(profile, dict):
        raise TypeError("Profile must be a dictionary.")

    required_fields = [
        "email",
        "name",
        "hiragana",
        "katakana",
        "level"
    ]

    for field in required_fields:
        if not profile.get(field):
            raise ValueError(f"Missing required profile field: {field}")

    email = str(profile["email"]).strip().lower()

    with get_connection() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO users (
                email,
                name,
                hiragana,
                katakana,
                level,
                explanation_language
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            email,
            profile["name"],
            profile["hiragana"],
            profile["katakana"],
            profile["level"],
            profile.get("explanation_language", "English")
        ))

        conn.commit()

    return True
