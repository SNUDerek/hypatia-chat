"""Create the private installation secrets once, before running the database setup."""

import os
import secrets
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
os.umask(0o077)
Path("secrets").mkdir(exist_ok=True)
for name in ("pepper", "database"):
    path = Path("secrets") / name
    if not path.exists():
        with path.open("x") as file:
            file.write(secrets.token_hex(32))
