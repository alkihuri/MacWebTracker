"""Authentication helpers for the local dashboard.

Credentials are never hard-coded. The dashboard refuses every request until
an administrator explicitly sets a password via the CLI
(``main.py set-dashboard-password``), which stores only a salted hash.
"""

from __future__ import annotations

import secrets

from werkzeug.security import check_password_hash, generate_password_hash

from core.storage import Storage

_PASSWORD_HASH_KEY = "dashboard_password_hash"
_SECRET_KEY_SETTING = "dashboard_secret_key"


def is_dashboard_configured(storage: Storage) -> bool:
    return storage.get_setting(_PASSWORD_HASH_KEY) is not None


def set_dashboard_password(storage: Storage, password: str) -> None:
    if not password:
        raise ValueError("password must not be empty")
    storage.set_setting(_PASSWORD_HASH_KEY, generate_password_hash(password))


def verify_dashboard_password(storage: Storage, password: str) -> bool:
    stored_hash = storage.get_setting(_PASSWORD_HASH_KEY)
    if stored_hash is None:
        return False
    return check_password_hash(stored_hash, password)


def get_or_create_secret_key(storage: Storage) -> str:
    secret_key = storage.get_setting(_SECRET_KEY_SETTING)
    if secret_key is None:
        secret_key = secrets.token_hex(32)
        storage.set_setting(_SECRET_KEY_SETTING, secret_key)
    return secret_key
