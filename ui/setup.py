"""Create a private initial administrator login for the database bootstrap."""
import os
from pathlib import Path
import secrets

os.chdir(Path(__file__).resolve().parent)
os.umask(0o077)
login = Path('login')
if not login.exists():
    with login.open('x') as file:
        file.write('admin:' + secrets.token_urlsafe(24) + '\n')
Path('.env').write_text(f'UI_UID={os.getuid()}\nUI_GID={os.getgid()}\n')
