"""Seed the first admin user from environment variables.

Idempotent: if a user with SEED_ADMIN_EMAIL already exists, does nothing.
Run after migrations: `python -m app.seed`
"""
import logging

from sqlalchemy import select

from .auth import hash_password
from .config import settings
from .database import SessionLocal
from .models import User, UserRole

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("prs.seed")


def seed_admin() -> None:
    if not (settings.SEED_ADMIN_EMAIL and settings.SEED_ADMIN_PASSWORD and settings.SEED_ADMIN_NAME):
        logger.info("Seed admin env vars not fully set; skipping seed.")
        return

    db = SessionLocal()
    try:
        email = settings.SEED_ADMIN_EMAIL.lower()
        existing = db.scalar(select(User).where(User.email == email))
        if existing:
            logger.info("Seed admin %s already exists; skipping.", email)
            return
        admin = User(
            name=settings.SEED_ADMIN_NAME,
            email=email,
            password_hash=hash_password(settings.SEED_ADMIN_PASSWORD),
            role=UserRole.admin,
            created_by=None,  # first seeded admin has no creator
            is_active=True,
        )
        db.add(admin)
        db.commit()
        logger.info("Seeded first admin user: %s", email)
    finally:
        db.close()


if __name__ == "__main__":
    seed_admin()
