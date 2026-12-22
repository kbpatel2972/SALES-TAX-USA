"""Sets a new password from this computer, for when nobody can sign in. Run: python -m app.reset_password"""
import getpass
import sys

from sqlalchemy import select

from .auth import audit, hash_password
from .db import SessionLocal
from .models import User


def main() -> int:
    with SessionLocal() as db:
        users = list(db.scalars(select(User).where(User.active).order_by(User.id)))
        if not users:
            print("No users yet. Start the app and create the administrator.")
            return 1
        for i, u in enumerate(users, 1):
            print(f"  {i}. {u.name}, {u.email}")
        pick = input("Number of the user: ").strip()
        if not pick.isdigit() or not 1 <= int(pick) <= len(users):
            return 1
        user = users[int(pick) - 1]
        new = getpass.getpass("New password, at least 12 characters (it does not show as you type): ")
        if len(new) < 12 or new != getpass.getpass("Type it again: "):
            print("The passwords were too short or did not match.")
            return 1
        user.password_hash = hash_password(new)
        user.token_version += 1
        audit(db, user, "user.password_reset_on_computer", None, user_id=user.id)
        db.commit()
        print("Changed. Sign in with the new password.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
