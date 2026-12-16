"""One-time bootstrap. Only this job needs the PostgreSQL administrator credential."""

import asyncio
import os
from pathlib import Path

import asyncpg
from security import DB, DB_PASSWORD, digest, hash_password, validate


async def migrate():
    conn = await asyncpg.connect(**DB, user="aegra", password=os.environ["POSTGRES_PASSWORD"])
    try:
        async with conn.transaction():
            if not await conn.fetchval("SELECT 1 FROM pg_roles WHERE rolname='hypatia_app'"):
                # DB_PASSWORD is a validated hex string. Store a SCRAM verifier.
                await conn.execute("SET LOCAL password_encryption='scram-sha-256'")
                await conn.execute(f"CREATE ROLE hypatia_app LOGIN PASSWORD '{DB_PASSWORD}'")
            await conn.execute(Path("schema.sql").read_text())
            if not await conn.fetchval("SELECT 1 FROM hypatia.users WHERE id='owner'"):
                username, password = Path("/run/bootstrap").read_text().rstrip("\n").split(":", 1)
                validate(username, "", password)
                await conn.execute(
                    """INSERT INTO hypatia.users(id,username,password_hash)
                                      VALUES ('owner',$1,$2)""",
                    username,
                    await hash_password(password),
                )
            verifier = digest("installation", "check")
            current = await conn.fetchval("SELECT value FROM hypatia.installation WHERE key='pepper'")
            if current and current != verifier:
                raise RuntimeError("Restore the original pepper before migrating.")
            await conn.execute(
                "INSERT INTO hypatia.installation VALUES ('pepper',$1) ON CONFLICT DO NOTHING", verifier
            )
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(migrate())
