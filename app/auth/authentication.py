
import re
import os
import threading
import time
import bcrypt
import jwt

from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

from app.db.database import (
    create_user,
    get_user_by_email
)

# Load environment variables
load_dotenv()

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
JWT_ALGORITHM = "HS256"
TOKEN_EXPIRE_MINUTES = 60

# Faculty sign-ups must be approved by an admin before they can log in
FACULTY_NEEDS_APPROVAL = os.getenv("FACULTY_NEEDS_APPROVAL", "true").strip().lower() != "false"

# ---------------- FAILED LOGIN LIMIT ----------------
# After MAX_FAILED_LOGINS wrong passwords for one email within
# LOCKOUT_SECONDS, that email is locked for LOCKOUT_SECONDS. This stops
# password guessing. Kept in memory: a backend restart clears it.

MAX_FAILED_LOGINS = 5
LOCKOUT_SECONDS = 15 * 60

_failed_logins = {}          # email -> [timestamps of recent failures]
_failed_lock = threading.Lock()


def _recent_failures(email, now):
    attempts = [t for t in _failed_logins.get(email, []) if now - t < LOCKOUT_SECONDS]
    _failed_logins[email] = attempts
    return attempts


def lockout_seconds_left(email):
    """Seconds until this email may try again, 0 if not locked."""

    now = time.time()

    with _failed_lock:
        attempts = _recent_failures(email, now)

        if len(attempts) < MAX_FAILED_LOGINS:
            return 0

        return int(LOCKOUT_SECONDS - (now - attempts[-MAX_FAILED_LOGINS])) + 1


def _record_failure(email):
    with _failed_lock:
        _recent_failures(email, time.time()).append(time.time())


def _clear_failures(email):
    with _failed_lock:
        _failed_logins.pop(email, None)


def is_valid_email(email):
    pattern = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
    return bool(re.match(pattern, email))


def register_user(full_name, email, password, role):

    if not all([full_name, email, password, role]):
        return False, "All fields are required."

    full_name = full_name.strip()
    email = email.strip().lower()
    role = role.strip().lower()

    if not full_name:
        return False, "Please enter your full name."

    if not is_valid_email(email):
        return False, "Please enter a valid email address."

    if role not in ["student", "faculty"]:
        return False, "Invalid account type."

    if len(password) < 8:
        return False, "Password must contain at least 8 characters."

    if len(password.encode("utf-8")) > 72:
        return False, "Password must not exceed 72 bytes."

    try:
        if get_user_by_email(email):
            return False, "An account with this email already exists."

        password_hash = bcrypt.hashpw(
            password.encode("utf-8"),
            bcrypt.gensalt()
        ).decode("utf-8")

        # Anyone can pick "faculty" on the sign-up form, and faculty see HR
        # and faculty policies, so an admin approves those accounts first.
        needs_approval = role == "faculty" and FACULTY_NEEDS_APPROVAL

        create_user(full_name, email, password_hash, role,
                    pending_approval=needs_approval)

        if needs_approval:
            return True, (
                "Account created. An administrator will approve your faculty "
                "account before you can log in."
            )

        return True, "Account created successfully."

    except Exception:
        return False, "Unable to create account. Please try again."


def login_user(email, password):

    if not email or not password:
        return False, "Please enter your email and password."

    email = email.strip().lower()

    wait = lockout_seconds_left(email)
    if wait:
        minutes = (wait + 59) // 60
        return False, (
            f"Too many failed attempts. Try again in {minutes} minute"
            f"{'s' if minutes != 1 else ''}."
        )

    try:
        user = get_user_by_email(email)

        if not user:
            _record_failure(email)
            return False, "Invalid email or password."

        password_matches = bcrypt.checkpw(
            password.encode("utf-8"),
            user["password_hash"].encode("utf-8")
        )

        if not password_matches:
            _record_failure(email)
            return False, "Invalid email or password."

        _clear_failures(email)

        # Checked after the password, so a stranger can't learn the
        # account's status by guessing emails
        if not user["is_active"]:
            if user["pending_approval"]:
                return False, (
                    "Your faculty account is waiting for an administrator's "
                    "approval."
                )
            return False, "This account is inactive."

        return True, {
            "id": user["id"],
            "name": user["full_name"],
            "email": user["email"],
            "role": user["role"]
        }

    except Exception:
        return False, "Unable to process login. Please try again."


# ---------------- JWT TOKEN CREATION ----------------

def create_access_token(user):

    if not JWT_SECRET_KEY:
        raise RuntimeError("JWT_SECRET_KEY is not configured.")

    payload = {
        "sub": user["email"],
        "exp": datetime.now(timezone.utc) + timedelta(
            minutes=TOKEN_EXPIRE_MINUTES
        )
    }

    token = jwt.encode(
        payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM
    )

    return token


# ---------------- JWT TOKEN VERIFICATION ----------------

def verify_access_token(token):

    if not JWT_SECRET_KEY:
        raise RuntimeError("JWT_SECRET_KEY is not configured.")

    try:
        payload = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM]
        )

        return payload

    except jwt.InvalidTokenError:
        return None
