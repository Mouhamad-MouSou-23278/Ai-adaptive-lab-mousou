#!/usr/bin/env python3
"""Create an admin/instructor user for initial setup."""
import asyncio
import sys
sys.path.insert(0, '.')
from app.core.database import AsyncSessionLocal, init_db
from app.core.security import get_password_hash
from app.models.user import User, UserRole
from sqlalchemy import select


async def create_admin(email: str, password: str, name: str, role: str = "instructor"):
    await init_db()
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(User).where(User.email == email))
        existing = result.scalar_one_or_none()
        if existing:
            print(f"User {email} already exists.")
            return
        user = User(
            email=email,
            hashed_password=get_password_hash(password),
            full_name=name,
            role=UserRole[role],
        )
        db.add(user)
        await db.commit()
        print(f"Created {role} user: {email}")


if __name__ == "__main__":
    email = input("Email: ")
    password = input("Password: ")
    name = input("Full name: ")
    role = input("Role (instructor/student/admin) [instructor]: ").strip() or "instructor"
    asyncio.run(create_admin(email, password, name, role))
