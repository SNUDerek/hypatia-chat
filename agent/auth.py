import hmac
import re
from pathlib import Path
from secrets import compare_digest

from langgraph_sdk import Auth

auth = Auth()
key = Path("/run/agent-key").read_text().strip()
if not key:
    raise RuntimeError("Agent key is empty")


@auth.authenticate
async def authenticate(headers: dict) -> dict:
    value = headers.get("authorization", headers.get("Authorization", ""))
    if compare_digest(value.encode(), f"Bearer {key}".encode()):
        # Private loopback administration uses the original owner's identity.
        return {"identity": "owner", "is_authenticated": True}
    match = re.fullmatch(r"Bearer (owner|[0-9a-f-]{36})\.([0-9a-f]{64})", value)
    if match:
        uid, mac = match.groups()
        expected = hmac.digest(key.encode(), uid.encode(), "sha256").hex()
        if compare_digest(mac, expected):
            return {"identity": uid, "is_authenticated": True}
    raise Auth.exceptions.HTTPException(status_code=401, detail="Invalid bearer token")
