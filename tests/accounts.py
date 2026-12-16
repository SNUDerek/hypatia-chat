"""Integration test against a running Hypatia stack. Creates and deletes disposable users."""

import os
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

UI = os.environ.get("TEST_UI", "http://127.0.0.1:8090")
CHAT = os.environ.get("TEST_CHAT", "http://127.0.0.1:8091")
RAW = os.environ.get("TEST_RAW", "http://127.0.0.1:8091")
admin_name, admin_password = (
    (Path(__file__).resolve().parents[1] / "ui/login").read_text().strip().split(":", 1)
)
password = secrets.token_urlsafe(20)
prefix = "qa_" + secrets.token_hex(6)
codes = set()


def browser():
    s = requests.Session()
    s.headers.update({"X-Chat-UI": "1", "User-Agent": "Hypatia-Check/1.0"})
    return s


def call(s, path, body=None, status=200, method=None, host=UI):
    r = s.request(
        method or ("GET" if body is None else "POST"),
        host + path,
        json=body,
        allow_redirects=False,
        timeout=150,
    )
    if r.status_code != status:
        raise RuntimeError(f"{path.split('/')[1]} expected {status}, received {r.status_code}")
    return r


def auth(key):
    s = requests.Session()
    s.headers.update({"Authorization": "Bearer " + key, "User-Agent": "Hypatia-Check/1.0"})
    return s


def invite():
    data = call(owner, "/account/admin/preview", {}).json()
    call(owner, "/account/admin/invites", data)
    codes.add(data["code"])
    return data["code"]


def register(index):
    s = browser()
    code = invite()
    form = dict(username=prefix + index, password=password, confirm=password, invite=code)
    call(s, "/account/register", dict(form, confirm="wrong"), 422)
    call(s, "/account/register", form)
    codes.discard(code)
    call(browser(), "/account/register", dict(form, username=prefix + "new"), 400)
    call(s, "/account/admin", status=403)
    call(s, "/account/admin/preview", {}, 403)
    call(s, "/account/admin/users/owner", method="DELETE", status=403)
    return s


def complete(s):
    data = dict(
        model="local",
        messages=[{"role": "user", "content": "Count from one to thirty."}],
        max_tokens=48,
        temperature=0,
        chat_template_kwargs={"enable_thinking": False},
    )
    result = call(s, "/v1/chat/completions", data, host=RAW).json()
    return result["usage"]["completion_tokens"]


def checks():
    call(browser(), "/account/me", status=401)
    call(owner, "/account/login", dict(username=admin_name, password=admin_password))
    call(owner, "/account/admin/users/owner", method="DELETE", status=403)
    preview = call(owner, "/account/admin/preview", {}).json()
    call(owner, "/account/admin/invites", preview)
    code = preview["code"]
    codes.add(code)

    def redeem(i):
        return (
            browser()
            .post(
                UI + "/account/register",
                json=dict(username=prefix + i, password=password, confirm=password, invite=code),
                timeout=30,
            )
            .status_code
        )

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(redeem, ["race1", "race2"])) == [200, 400]
    codes.discard(code)
    call(owner, "/account/admin/invites", preview, 409)
    print("Simultaneous invite redemption and duplicate preview checks passed")
    first, second = register("a"), register("b")
    data = dict(
        username=prefix + "updated",
        name="Test",
        current_password=password,
        password=password + "2",
        confirm=password + "2",
    )
    call(first, "/account/me", data, method="PATCH")
    call(first, "/account/logout", {})
    call(first, "/account/login", dict(username=data["username"], password=password), 401)
    call(first, "/account/login", dict(username=data["username"], password=data["password"]))
    print("Registration, invite consumption, profile, logout and administrator permissions passed")
    obsolete = auth(call(first, "/account/token", {}).json()["token"])
    a, b = [auth(call(s, "/account/token", {}).json()["token"]) for s in (first, second)]
    for client in (obsolete, requests.Session()):
        call(client, "/threads", {}, 401, host=CHAT)
        call(client, "/v1/models", status=401, host=RAW)
    call(a, "/assistants/search", {}, host=CHAT)
    tid = call(a, "/threads", {}, host=CHAT).json()["thread_id"]
    path = "/threads/" + tid
    run = dict(
        assistant_id="chat",
        input={"messages": [{"type": "human", "content": "Say hello in two words."}]},
    )
    for other, host, root in [(b, CHAT, path), (owner, UI, "/api" + path)]:
        for method, tail in [
            ("GET", ""),
            ("GET", "/state"),
            ("GET", "/history"),
            ("POST", "/history"),
            ("PATCH", ""),
            ("POST", "/runs/wait"),
            ("POST", "/runs/stream"),
            ("DELETE", ""),
        ]:
            call(other, root + tail, run if method in ("POST", "PATCH") else None, 404, method, host)
    assert call(b, "/threads/search", {}, host=CHAT).json() == []
    assert call(b, "/threads", host=CHAT).json()["threads"] == []
    print("Token rotation and thread isolation passed")
    r = call(a, path + "/runs/stream", run, host=CHAT)
    assert "event: end" in r.text and "success" in r.text
    assert len(call(first, "/api" + path + "/state").json()["values"]["messages"]) == 2
    assert call(a, path + "/runs/wait", run, host=CHAT).json()["messages"][-1]["content"]
    assert call(a, path + "/history", {}, host=CHAT).json()
    print("Aegra streaming, history and browser/API continuity passed")
    start = time.monotonic()
    with ThreadPoolExecutor(2) as pool:
        tokens = list(pool.map(complete, [a, b]))
    print("Concurrent completions", tokens, "tokens in", round(time.monotonic() - start, 2), "seconds")
    data = dict(model="local", prompt="One two", max_tokens=8, stream=True)
    assert "[DONE]" in call(a, "/v1/completions", data, host=RAW).text
    call(second, "/account/token", method="DELETE")
    call(b, "/v1/models", status=401, host=RAW)
    remove()
    call(first, "/account/me", status=401)
    call(a, "/threads", {}, 401, host=CHAT)
    call(a, "/v1/models", status=401, host=RAW)
    print("Deletion and session/token revocation passed", tid)


def remove():
    for u in call(owner, "/account/admin").json()["users"]:
        if u["username"] in [
            prefix + suffix for suffix in ("a", "b", "updated", "new", "race1", "race2")
        ]:
            call(owner, "/account/admin/users/" + u["id"], method="DELETE")


if __name__ == "__main__":
    owner = browser()
    try:
        checks()
    finally:
        if owner.cookies:
            remove()
            for code in codes:
                call(owner, "/account/admin/invites/" + code, method="DELETE")
            call(owner, "/account/logout", {})
