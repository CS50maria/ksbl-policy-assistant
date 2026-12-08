
import bcrypt

from app.db.database import (
    create_user,
    get_user_by_email
)


def register_user(full_name, email, password, role):

    # Validate required fields
    if not all([full_name, email, password, role]):
        return False, "All fields are required."

    # Only students and faculty can self-register
    role = role.strip().lower()

    if role not in ["student", "faculty"]:
        return False, "Invalid account type."

    if len(password) < 8:
        return False, "Password must contain at least 8 characters."

    email = email.strip().lower()

    # Check if email already exists
    if get_user_by_email(email):
        return False, "An account with this email already exists."

    # Securely hash password
    password_hash = bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt()
    ).decode("utf-8")

    try:
        create_user(
            full_name,
            email,
            password_hash,
            role
        )

        return True, "Account created successfully."

    except Exception:
        return False, "Unable to create account."


def login_user(email, password):

    if not email or not password:
        return False, "Please enter your email and password."

    user = get_user_by_email(email.strip().lower())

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
