
import re
import bcrypt

from app.db.database import (
    create_user,
    get_user_by_email
)


# ---------------- EMAIL VALIDATION ----------------

def is_valid_email(email):
    """
    Checks whether the email has a valid format.
    """

    pattern = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"

    return bool(re.match(pattern, email))


# ---------------- USER REGISTRATION ----------------

def register_user(full_name, email, password, role):
    """
    Registers a new student or faculty member.
    Passwords are stored as secure bcrypt hashes.
    """

    # Check required fields
    if not all([full_name, email, password, role]):
        return False, "All fields are required."

    full_name = full_name.strip()
    email = email.strip().lower()
    role = role.strip().lower()

    # Validate name
    if not full_name:
        return False, "Please enter your full name."

    # Validate email
    if not is_valid_email(email):
        return False, "Please enter a valid email address."

    # Restrict public registration
    if role not in ["student", "faculty"]:
        return False, "Invalid account type."

    # Validate password
    if len(password) < 8:
        return False, "Password must contain at least 8 characters."

    if len(password.encode("utf-8")) > 72:
        return False, "Password must not exceed 72 bytes."

    # Check for existing account
    try:
        if get_user_by_email(email):
            return False, "An account with this email already exists."

        # Hash password
        password_hash = bcrypt.hashpw(
            password.encode("utf-8"),
            bcrypt.gensalt()
        ).decode("utf-8")

        # Save user
        create_user(
            full_name,
            email,
            password_hash,
            role
        )

        return True, "Account created successfully."

    except Exception:
        return False, "Unable to create account. Please try again."


# ---------------- USER LOGIN ----------------

def login_user(email, password):
    """
    Verifies login credentials and returns user information.
    """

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
