#!/usr/bin/env python3
"""Create initial admin user. Run from project root.
Usage: python scripts/create_admin.py [username] [email] [password]
       Or set ADMIN_USERNAME, ADMIN_EMAIL, ADMIN_PASSWORD in .env"""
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

# Use sync URL for script - aiosqlite
from semantic_cache.config import get_settings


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
    username = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("ADMIN_USERNAME", "admin")
    email = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("ADMIN_EMAIL", "admin@example.com")
    password = sys.argv[3] if len(sys.argv) > 3 else os.environ.get("ADMIN_PASSWORD", "admin123")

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
            role="admin",
        )
        session.add(user)
        await session.commit()
        print(f"Created admin user: {username} ({email})")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
