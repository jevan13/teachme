"""Read and initialise TeachMe's shared local configuration."""

import os
from pathlib import Path
from secrets import token_urlsafe

from dotenv import dotenv_values, set_key

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
LOCAL_SECRETS = {
    "TEACHME_POSTGRES_PASSWORD": ".env.postgres",
    "TEACHME_ADMIN_TOKEN": ".env.admin",
}


def setting(name: str) -> str | None:
    """Prefer explicitly supplied environment variables over the local file."""
    return os.getenv(name) or dotenv_values(ENV_FILE, encoding="utf-8-sig").get(name)


def initialize_local_env() -> None:
    """Preserve existing values and migrate local secrets from older setups."""
    local = dotenv_values(ENV_FILE, encoding="utf-8-sig")
    for name, legacy_file in LOCAL_SECRETS.items():
        if local.get(name) or os.getenv(name):
            continue
        legacy = dotenv_values(ENV_FILE.with_name(legacy_file), encoding="utf-8-sig")
        set_key(ENV_FILE, name, legacy.get(name) or token_urlsafe(32))


if __name__ == "__main__":
    initialize_local_env()
