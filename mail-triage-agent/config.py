"""Load/save credentials to a local .env file (gitignored). Optional persistence."""
from __future__ import annotations

import os
from pathlib import Path

ENV_PATH = Path(__file__).parent / ".env"

# The keys we persist. Everything else stays in session memory only.
FIELDS = [
    "IMAP_HOST",
    "IMAP_PORT",
    "IMAP_USER",
    "IMAP_PASSWORD",
    "PROVIDER",
    "MODEL",
    "API_KEY",
    "BASE_URL",
    "USER_NAME",
    "TONE",
]


def load_env() -> dict[str, str]:
    """Read saved values from .env (if present). Returns {} when absent."""
    if not ENV_PATH.exists():
        return {}
    values: dict[str, str] = {}
    for line in ENV_PATH.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        if key in FIELDS:
            values[key] = val.strip().strip('"')
    return values


def save_env(values: dict[str, str]) -> None:
    """Persist the given fields to .env (0600 perms so secrets stay local)."""
    lines = ["# Saved by mail-triage-agent. Do NOT commit this file.\n"]
    for key in FIELDS:
        val = values.get(key, "")
        lines.append(f'{key}="{val}"')
    ENV_PATH.write_text("\n".join(lines) + "\n")
    try:
        os.chmod(ENV_PATH, 0o600)
    except OSError:
        pass


def clear_env() -> None:
    if ENV_PATH.exists():
        ENV_PATH.unlink()
