import os
from pathlib import Path

CODEX_SEARCH_URL = "https://chatgpt.com/backend-api/codex/alpha/search"
CODEX_REFRESH_URL = "https://chatgpt.com/backend-api/auth/refresh"


def home_dir() -> Path:
    return Path(os.environ.get("USERPROFILE") or os.environ.get("HOME") or Path.home())


def codex_auth_path() -> Path:
    override = os.environ.get("CODEX_AUTH_FILE")
    if override:
        return Path(override)
    return home_dir() / ".codex" / "auth.json"
