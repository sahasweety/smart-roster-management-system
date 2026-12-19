"""
Idempotent bootstrap script for production demo user accounts ONLY.
Requires DEMO_ADMIN_PASSWORD and DEMO_MANAGER_PASSWORD environment variables.
Does not modify any other tables or call any seed/repair functions.
"""
import os
from typing import Optional

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import hash_password, verify_password
from app.models.organization import User


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ValueError(f"Missing required environment variable: {name}")
    return value


def bootstrap_demo_users(db: Optional[Session] = None) -> dict:
    admin_password = _require_env("DEMO_ADMIN_PASSWORD")
    manager_password = _require_env("DEMO_MANAGER_PASSWORD")

    demo_users = [
        {
            "email": "ops.director@rosterflow.io",
            "full_name": "Ananya Sharma",
            "role": "admin",
            "password": admin_password,
        },
        {
            "email": "manager@rosterflow.io",
            "full_name": "Rohan Verma",
            "role": "ops_manager",
            "password": manager_password,
        },
    ]

    owns_session = db is None
    session = db if db is not None else SessionLocal()
    results = []
    try:
        for spec in demo_users:
            user = session.query(User).filter(User.email == spec["email"]).first()
            pw_hash = hash_password(spec["password"])
            if user is None:
                user = User(
                    email=spec["email"],
                    full_name=spec["full_name"],
                    hashed_password=pw_hash,
                    role=spec["role"],
                    is_active=True,
                )
                session.add(user)
                action = "created"
            else:
                user.hashed_password = pw_hash
                user.is_active = True
                action = "updated"

            session.flush()
            verified = verify_password(spec["password"], user.hashed_password)
            results.append(
                {
                    "email": spec["email"],
                    "role": spec["role"],
                    "action": action,
                    "verified": verified,
                }
            )

        session.commit()
        return {"accounts": results}
    except Exception:
        session.rollback()
        raise
    finally:
        if owns_session:
            session.close()


if __name__ == "__main__":
    print(bootstrap_demo_users())
