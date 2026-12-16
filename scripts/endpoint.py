"""Shared URL handling for the terminal clients."""

import argparse
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

LLM = "http://127.0.0.1:8088"
AGENT = "http://127.0.0.1:2026"


def base_url(value):
    value = value.rstrip("/")
    url = urlsplit(value)
    if not url.hostname or url.username is not None or url.query or url.fragment:
        raise argparse.ArgumentTypeError("Expected a base URL without credentials, query or fragment")
    if url.scheme != "https" and not (
        url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        raise argparse.ArgumentTypeError("Use HTTPS for remote endpoints")
    return value


def llm_url(value):
    return base_url(value).removesuffix("/v1")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        # Never forward the bearer key to a redirect target.
        return None


client = build_opener(NoRedirect)
client.addheaders = [("User-Agent", "llm-server-client/1.0")]


def credentials(url, key_path):
    """Only use installation keys for their original, private loopback endpoints."""
    import os
    from getpass import getpass

    token = os.getenv("HYPATIA_TOKEN", "").strip()
    fallback = AGENT if key_path.name == "agent-key" else LLM
    if token and url == fallback:
        url = "http://127.0.0.1:8091"
    if not token and url == fallback:
        return url, key_path.read_text().strip()
    if not token:
        token = getpass("Hypatia API token: ").strip()
    if not token.startswith("hyp_"):
        raise SystemExit("Generate a personal API token in Account.")
    return url, token
