"""Give an existing user administrator rights: python -m app.make_admin you@example.com"""
import sys

from sqlalchemy import select

from . import mail
from .db import SessionLocal
from .models import AuditLog, User

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with SessionLocal() as db:
        user = db.scalars(select(User).where(User.email == sys.argv[1].lower())).first()
        if not user:
            sys.exit("No such user. Register first.")
        if mail.configured() and user.email_verified_at is None:
            sys.exit("That email is not confirmed yet. Confirm it first.")
        user.is_admin = True
        db.add(AuditLog(user_id=user.id, action="made_admin"))
        db.commit()
        print("Done")
