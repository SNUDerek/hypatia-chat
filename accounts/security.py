import asyncio
import hmac
import re
from pathlib import Path

import asyncpg
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException

PEPPER = Path("/run/secrets/pepper").read_bytes().strip()
DB_PASSWORD = Path("/run/secrets/database").read_text().strip()
if len(PEPPER) < 32 or not re.fullmatch("[0-9a-f]{64}", DB_PASSWORD):
    raise RuntimeError("Invalid secrets")
DB = dict(host="postgres", database="aegra")
hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
workers = asyncio.Semaphore(2)


def digest(kind, value):
    return hmac.digest(PEPPER, (kind + ":" + value).encode(), "sha256")


def validate(username, name, password=None):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{3,32}", username):
        raise HTTPException(422, "Use 3–32 letters, digits, underscores or hyphens for your username.")
    if len(name) > 80 or (name and not name.isprintable()):
        raise HTTPException(422, "Use up to 80 printable characters for your name.")
    if password is not None and (not 12 <= len(password) <= 128 or not password.strip()):
        raise HTTPException(422, "Use a password of 12–128 characters.")


async def hash_password(password):
    async with workers:
        return await asyncio.to_thread(hasher.hash, digest("password", password))


async def matches(encoded, password):
    try:
        async with workers:
            return await asyncio.to_thread(hasher.verify, encoded, digest("password", password))
    except VerifyMismatchError:
        return False


async def connect():
    return await asyncpg.create_pool(
        **DB, user="hypatia_app", password=DB_PASSWORD, min_size=1, max_size=8, command_timeout=15
    )
