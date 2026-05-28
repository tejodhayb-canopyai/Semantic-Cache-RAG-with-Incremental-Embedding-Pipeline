#!/usr/bin/env python3
"""Create a user with specified role. Run from project root.

Usage:
  python scripts/create_user.py <username> <email> <password> [role]

Roles: user (default), hr_user, admin

Examples:
  python scripts/create_user.py jane jane@example.com secret123 hr_user
  python scripts/create_user.py bob bob@example.com secret123 user
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv

load_dotenv()

from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from api.auth import get_password_hash
from api.models import User
from api.database import Base

from semantic_cache.config import get_settings

VALID_ROLES = ("user", "hr_user", "admin")


async def main():
    from pathlib import Path

    Path("data").mkdir(exist_ok=True)
    settings = get_settings()
    url = settings.database_url
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: Base.metadata.create_all(c))

    AsyncSessionLocal = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    if len(sys.argv) < 4:
        print(__doc__)
        sys.exit(1)

    username = sys.argv[1]
    email = sys.argv[2]
    password = sys.argv[3]
    role = sys.argv[4] if len(sys.argv) > 4 else "user"

    if role not in VALID_ROLES:
        print(f"Invalid role. Must be one of: {', '.join(VALID_ROLES)}")
        sys.exit(1)

    if len(password) < 8:
        print("Password must be at least 8 characters")
        sys.exit(1)

    async with AsyncSessionLocal() as session:
        result = await session.execute(select(User).where(User.username == username))
        if result.scalar_one_or_none():
            print(f"User {username} already exists")
            sys.exit(0)
        user = User(
            username=username,
            email=email,
            hashed_password=get_password_hash(password),
            role=role,
        )
        session.add(user)
        await session.commit()
        print(f"Created user: {username} ({email}) with role '{role}'")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
