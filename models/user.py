"""
models/user.py - User Data Model & Identity Helper
==================================================
Demonstrates:
  - Theme D: Virtual Identity
    * Password hashing using Werkzeug (never storing plaintext passwords)
    * Unique identity constraints (username and email)
    * Session authentication verification
"""

from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db
import sqlite3
import secrets
import re


class UserModel:
    """Handles all user database operations using parameterized queries."""

    @staticmethod
    def create_user(username, email, password):
        """
        Creates a new user record with securely hashed password.
        Uses Werkzeug's generate_password_hash (scrypt/pbkdf2).
        Returns:
            (user_id, None) on success
            (None, error_message) on failure
        """
        db = get_db()
        # Hash password securely with salt
        password_hash = generate_password_hash(password)

        try:
            cursor = db.execute(
                """
                INSERT INTO users (username, email, password_hash)
                VALUES (?, ?, ?)
                """,
                (username.strip(), email.strip().lower(), password_hash)
            )
            db.commit()
            return cursor.lastrowid, None
        except sqlite3.IntegrityError as e:
            err = str(e).lower()
            if "email" in err:
                return None, "An account with this email address already exists."
            elif "username" in err:
                return None, "This username is already taken. Please choose another."
            return None, "Registration failed due to a database constraint."
        except Exception as e:
            return None, f"An unexpected error occurred: {str(e)}"

    @staticmethod
    def get_by_email(email):
        """Retrieves user row by email (case-insensitive)."""
        db = get_db()
        return db.execute(
            "SELECT * FROM users WHERE LOWER(email) = LOWER(?)",
            (email.strip(),)
        ).fetchone()

    @staticmethod
    def get_by_username(username):
        """Retrieves user row by username (case-insensitive)."""
        db = get_db()
        return db.execute(
            "SELECT * FROM users WHERE LOWER(username) = LOWER(?)",
            (username.strip(),)
        ).fetchone()

    @staticmethod
    def get_by_id(user_id):
        """Retrieves user row by primary key id."""
        db = get_db()
        return db.execute(
            """
            SELECT id, username, email, profile_pic, created_at,
                   email_mfa_enabled AS mfa_enabled
            FROM users WHERE id = ?
            """,
            (user_id,)
        ).fetchone()

    @staticmethod
    def update_profile_pic(user_id, filename):
        """Updates user's custom profile picture filename."""
        db = get_db()
        db.execute(
            "UPDATE users SET profile_pic = ? WHERE id = ?",
            (filename, user_id)
        )
        db.commit()

    @staticmethod
    def remove_profile_pic(user_id):
        """Removes user's custom profile picture, reverting to avatar."""
        db = get_db()
        db.execute(
            "UPDATE users SET profile_pic = NULL WHERE id = ?",
            (user_id,)
        )
        db.commit()

    @staticmethod
    def email_mfa_enabled(user_id):
        """Returns whether email OTP verification is enabled for an account."""
        row = get_db().execute(
            "SELECT email_mfa_enabled FROM users WHERE id = ?",
            (user_id,)
        ).fetchone()
        return bool(row["email_mfa_enabled"]) if row else False

    @staticmethod
    def set_email_mfa(user_id, enabled):
        """Enables or disables email OTP verification for an account."""
        db = get_db()
        db.execute(
            "UPDATE users SET email_mfa_enabled = ? WHERE id = ?",
            (int(enabled), user_id)
        )
        db.commit()

    @staticmethod
    def verify_password(stored_hash, password):
        """Verifies plaintext password against the stored cryptographic hash."""
        return check_password_hash(stored_hash, password)

    @staticmethod
    def get_user_stats(user_id):
        """
        Aggregates gaming performance metrics for the authenticated user.
        Calculates:
          - Total games played
          - Highest single-game score
          - Cumulative score
          - Average score
        """
        db = get_db()
        row = db.execute(
            """
            SELECT 
                COUNT(*) AS total_games,
                COALESCE(MAX(score), 0) AS highest_score,
                COALESCE(SUM(score), 0) AS total_score,
                COALESCE(ROUND(AVG(score), 1), 0.0) AS average_score
            FROM scores
            WHERE user_id = ?
            """,
            (user_id,)
        ).fetchone()

        return {
            "total_games": row["total_games"],
            "highest_score": row["highest_score"],
            "total_score": row["total_score"],
            "average_score": row["average_score"]
        }

    @staticmethod
    def get_or_create_google_user(email, full_name=None):
        """
        Retrieves or registers an authenticated Google user.
        Links Google virtual identity to SQLite users table.
        """
        db = get_db()
        clean_email = email.strip().lower()
        user = UserModel.get_by_email(clean_email)
        if user:
            return user, None

        # Derive a base username from the email or full_name
        if full_name and full_name.strip():
            base_username = re.sub(r'[^a-zA-Z0-9_]', '', full_name.strip().replace(' ', '_'))
        else:
            base_username = clean_email.split('@')[0]
            base_username = re.sub(r'[^a-zA-Z0-9_]', '', base_username)

        if len(base_username) < 3:
            base_username = f"user_{base_username}"
        base_username = base_username[:18]

        # Ensure uniqueness of username
        candidate = base_username
        counter = 1
        while UserModel.get_by_username(candidate) is not None:
            candidate = f"{base_username[:14]}_{counter}"
            counter += 1

        # Generate a high-entropy random password hash for OAuth user
        random_pw = secrets.token_urlsafe(32)
        password_hash = generate_password_hash(random_pw)

        try:
            cursor = db.execute(
                """
                INSERT INTO users (username, email, password_hash)
                VALUES (?, ?, ?)
                """,
                (candidate, clean_email, password_hash)
            )
            db.commit()
            new_user = UserModel.get_by_id(cursor.lastrowid)
            return new_user, None
        except Exception as e:
            return None, f"Failed to register Google user: {str(e)}"
