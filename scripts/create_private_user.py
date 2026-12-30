"""Create one private EvalForge account directly in the database.

Works while registration is closed (EVALFORGE_ALLOW_REGISTRATION=false) because it
does not use the HTTP API. The password is read only from the EVALFORGE_NEW_PASSWORD
environment variable or an interactive getpass prompt. It is never printed or logged.

    export EVALFORGE_NEW_PASSWORD   # or let the script prompt
    python scripts/create_private_user.py --email you@example.com

Idempotent: an existing email is left unchanged (its password is not modified).
Run from apps/api so evalforge_api is importable, with DATABASE_URL set.
"""

import argparse
import getpass
import os
import re
import sys

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 200
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def read_password():
    password = os.environ.get("EVALFORGE_NEW_PASSWORD")
    if not password:
        if not sys.stdin.isatty():
            raise SystemExit("Set EVALFORGE_NEW_PASSWORD or run in a terminal to be prompted.")
        password = getpass.getpass("New password: ")
        if getpass.getpass("Repeat password: ") != password:
            raise SystemExit("Passwords do not match.")
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise SystemExit(f"The password must be {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters.")
    return password


def create(email, password):
    """Return True when the account was created, False when it already existed."""
    from sqlalchemy import select
    from evalforge_api.configuration import reserved_demo_email
    from evalforge_api.db import Membership, Project, Session, User, Workspace
    from evalforge_api.security import passwords

    email = email.strip().lower()
    if not EMAIL.match(email) or len(email) > 254:
        raise SystemExit("Invalid email address.")
    if reserved_demo_email(email):
        raise SystemExit("The demo email is reserved in production.")
    with Session() as db:
        if db.scalar(select(User).where(User.email == email)):
            return False
        user = User(email=email, password_hash=passwords.hash(password))
        workspace = Workspace(name="Personal workspace")
        db.add_all([user, workspace])
        db.flush()
        db.add_all(
            [
                Membership(workspace_id=workspace.id, user_id=user.id, role="owner"),
                Project(workspace_id=workspace.id, name="Evaluation lab"),
            ]
        )
        db.commit()
        return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--email", required=True)
    args = parser.parse_args(argv)
    password = read_password()
    created = create(args.email, password)
    print("Created account." if created else "Account already exists; nothing changed.")


if __name__ == "__main__":
    main()
