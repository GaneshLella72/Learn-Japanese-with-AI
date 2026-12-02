
import sqlite3
import hashlib
import secrets
import hmac
import re

from pathlib import Path


# =====================================================
# DATABASE SETTINGS
# =====================================================

BASE_DIR = Path(__file__).resolve().parent.parent

DB_PATH = BASE_DIR / "nihongo_auth.db"


# =====================================================
# DATABASE CONNECTION
# =====================================================

def get_connection():

    connection = sqlite3.connect(DB_PATH)

    connection.row_factory = sqlite3.Row

    return connection


# =====================================================
# INITIALIZE DATABASE
# =====================================================

def initialize_database():

    connection = get_connection()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS users (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            full_name TEXT NOT NULL,

            email TEXT NOT NULL UNIQUE,

            password_hash TEXT NOT NULL,

            password_salt TEXT NOT NULL,

            level TEXT NOT NULL,

            hiragana TEXT NOT NULL,

            katakana TEXT NOT NULL,

            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP

        )
    """)

    connection.commit()
    connection.close()


# =====================================================
# PASSWORD HASHING
# =====================================================

def hash_password(password, salt=None):

    if salt is None:
        salt = secrets.token_bytes(16)

    else:
        salt = bytes.fromhex(salt)

    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        600000
    )

    return (
        password_hash.hex(),
        salt.hex()
    )


# =====================================================
# EMAIL VALIDATION
# =====================================================

def validate_email(email):

    pattern = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

    return bool(
        re.match(pattern, email)
    )


# =====================================================
# REGISTER USER
# =====================================================

def register_user(
    full_name,
    email,
    password,
    level,
    hiragana,
    katakana
):

    full_name = full_name.strip()
    email = email.strip().lower()

    if not full_name:
        return False, "Please enter your full name."

    if not validate_email(email):
        return False, "Please enter a valid email address."

    if len(password) < 8:
        return False, "Password must contain at least 8 characters."

    if level not in [
        "Beginner",
        "N5",
        "N4",
        "N3",
        "N2",
        "N1"
    ]:
        return False, "Please select a valid Japanese level."

    if hiragana not in ["Yes", "No", "Learning"]:
        return False, "Please select your Hiragana knowledge."

    if katakana not in ["Yes", "No", "Learning"]:
        return False, "Please select your Katakana knowledge."

    password_hash, password_salt = hash_password(
        password
    )

    try:

        connection = get_connection()

        connection.execute("""
            INSERT INTO users (

                full_name,
                email,
                password_hash,
                password_salt,
                level,
                hiragana,
                katakana

            )

            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            full_name,
            email,
            password_hash,
            password_salt,
            level,
            hiragana,
            katakana
        ))

        connection.commit()
        connection.close()

        return True, "Your account has been created successfully!"

    except sqlite3.IntegrityError:

        return False, "An account with this email already exists."

    except Exception as error:

        return False, f"Registration error: {error}"


# =====================================================
# AUTHENTICATE USER
# =====================================================

def authenticate_user(email, password):

    email = email.strip().lower()

    try:

        connection = get_connection()

        user = connection.execute("""
            SELECT *
            FROM users
            WHERE email = ?
        """, (email,)).fetchone()

        connection.close()

        if not user:
            return False, "Incorrect email or password.", None

        entered_hash, _ = hash_password(
            password,
            user["password_salt"]
        )

        if not hmac.compare_digest(
            entered_hash,
            user["password_hash"]
        ):

            return False, "Incorrect email or password.", None

        profile = get_profile(email)

        return True, "Login successful!", profile

    except Exception as error:

        return False, f"Login error: {error}", None


# =====================================================
# GET USER PROFILE
# =====================================================

def get_profile(email):

    email = email.strip().lower()

    connection = get_connection()

    user = connection.execute("""
        SELECT
            id,
            full_name,
            email,
            level,
            hiragana,
            katakana,
            created_at
        FROM users
        WHERE email = ?
    """, (email,)).fetchone()

    connection.close()

    if not user:
        return None

    return {
        "id": user["id"],
        "full_name": user["full_name"],
        "name": user["full_name"],
        "email": user["email"],
        "level": user["level"],
        "jlpt_level": user["level"],
        "hiragana": user["hiragana"],
        "katakana": user["katakana"],
        "created_at": user["created_at"]
    }
