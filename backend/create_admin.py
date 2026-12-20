"""Safe local CLI tool to create or promote a ScholarGo admin account.

Never hard-code a default admin password. Run locally on the developer/host machine:

    python backend/create_admin.py --email admin@example.com --name "Catalogue Admin"
    python backend/create_admin.py --email existing@example.com --promote-existing
"""

import argparse
import getpass
import os
import re
import sys

from werkzeug.security import generate_password_hash

from db import get_db_connection
from update_database import migrate


def create_or_promote_admin(email, full_name=None, password=None, promote_existing=False):
    normalized_email = (email or "").strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized_email):
        raise ValueError("Provide a valid email address.")

    migrate()
    connection = get_db_connection()
    try:
        existing = connection.execute(
            "SELECT id, full_name, email, role FROM users WHERE email = ?",
            (normalized_email,),
        ).fetchone()

        if promote_existing:
            if not existing:
                raise ValueError(f"No existing user found with email: {normalized_email}")
            connection.execute(
                "UPDATE users SET role = 'admin' WHERE id = ?",
                (existing["id"],),
            )
            connection.commit()
            return {
                "action": "promoted",
                "id": existing["id"],
                "email": existing["email"],
                "role": "admin",
            }

        if existing:
            raise ValueError(
                f"Account already exists for {normalized_email}. "
                "Pass --promote-existing to grant admin role to this account."
            )

        clean_name = (full_name or "").strip()
        if not clean_name or len(clean_name) > 100:
            raise ValueError("Provide a valid --name (1 to 100 characters).")

        if not password or len(password) < 10 or len(password) > 128:
            raise ValueError("Admin password must be between 10 and 128 characters.")

        password_hash = generate_password_hash(password)
        cursor = connection.execute(
            """
            INSERT INTO users (full_name, email, password_hash, role)
            VALUES (?, ?, ?, 'admin')
            """,
            (clean_name, normalized_email, password_hash),
        )
        connection.commit()
        return {
            "action": "created",
            "id": cursor.lastrowid,
            "email": normalized_email,
            "role": "admin",
        }
    finally:
        connection.close()


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Safely bootstrap or promote a local ScholarGo admin account."
    )
    parser.add_argument("--email", required=True, help="Admin account email address")
    parser.add_argument("--name", help="Full name (required when creating a new admin)")
    parser.add_argument(
        "--promote-existing",
        action="store_true",
        help="Promote an existing registered user account to admin",
    )
    args = parser.parse_args(argv)

    password = None
    if not args.promote_existing:
        password = os.environ.get("SCHOLARGO_ADMIN_PASSWORD")
        if not password:
            password = getpass.getpass("Enter new admin password (min 10 chars): ")
            confirm = getpass.getpass("Confirm admin password: ")
            if password != confirm:
                print("Error: Passwords do not match.", file=sys.stderr)
                return 1

    try:
        result = create_or_promote_admin(
            email=args.email,
            full_name=args.name,
            password=password,
            promote_existing=args.promote_existing,
        )
        print(
            f"Success: {result['action']} admin account "
            f"(id={result['id']}, email={result['email']}, role={result['role']})."
        )
        return 0
    except ValueError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
