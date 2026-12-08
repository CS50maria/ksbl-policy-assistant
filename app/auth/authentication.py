
import re
import os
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

        create_user(full_name, email, password_hash, role)

        return True, "Account created successfully."

    except Exception:
        return False, "Unable to create account. Please try again."


def login_user(email, password):

    if not email or not password:
        return False, "Please enter your email and password."

    email = email.strip().lower()

    try:
        user = get_user_by_email(email)

        if not user:
            return False, "Invalid email or password."

        if not user["is_active"]:
            return False, "This account is inactive."

        password_matches = bcrypt.checkpw(
            password.encode("utf-8"),
            user["password_hash"].encode("utf-8")
        )

        if not password_matches:
            return False, "Invalid email or password."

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
