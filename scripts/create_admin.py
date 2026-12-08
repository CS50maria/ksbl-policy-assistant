"""
Create an admin account for the KSBL Policy Assistant.

Public signup only allows student and faculty accounts, so the first
admin (who uploads policy documents) must be created with this script.

Run from the project root:
    python -m scripts.create_admin
"""

from getpass import getpass

import bcrypt

from app.auth.authentication import is_valid_email
from app.db.database import (
    initialize_database,
    get_user_by_email,
    create_user
)


def main():

    initialize_database()

    print("Create a KSBL Policy Assistant admin account\n")

    full_name = input("Full name: ").strip()
    email = input("Email: ").strip().lower()

    if not full_name:
        print("Error: full name is required.")
        return

    if not is_valid_email(email):
        print("Error: please enter a valid email address.")
        return

    if get_user_by_email(email):
        print("Error: an account with this email already exists.")
        return

    password = getpass("Password (min 8 characters): ")
    confirm_password = getpass("Confirm password: ")

    if password != confirm_password:
        print("Error: passwords do not match.")
        return

    if len(password) < 8:
        print("Error: password must contain at least 8 characters.")
        return

    if len(password.encode("utf-8")) > 72:
        print("Error: password must not exceed 72 bytes.")
        return

    password_hash = bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt()
    ).decode("utf-8")

    create_user(full_name, email, password_hash, "admin")

    print(f"\nAdmin account created for {email}. You can now log in.")


if __name__ == "__main__":
    main()
