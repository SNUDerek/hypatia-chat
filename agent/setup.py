"""Generate credentials once without overwriting existing secrets."""
import os
import secrets
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
os.umask(0o077)
for filename, prefix in (("agent-key", ""), (".env", "POSTGRES_PASSWORD=")):
    if not Path(filename).exists():
        with open(filename, "x") as file:
            print(prefix + secrets.token_hex(32), file=file)
if "AGENT_UID=" not in Path(".env").read_text():
    with open(".env", "a") as file:
        print(f"AGENT_UID={os.getuid()}\nAGENT_GID={os.getgid()}", file=file)
