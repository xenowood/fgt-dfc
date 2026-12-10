"""Persistent configuration for fgt-dfc.

Settings and the rule list live in  $XDG_CONFIG_HOME/fgt-dfc/config.json
(normally ~/.config/fgt-dfc/config.json).  The API token is kept in the
desktop keyring through libsecret; if no keyring is available it falls
back to the config file (written with mode 0600).
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict

APP_NAME = "fgt-dfc"


def _config_dir() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, APP_NAME)


CONFIG_PATH = os.path.join(_config_dir(), "config.json")


@dataclass
class Rule:
    policy: str          # exact FortiGate policy name
    label: str = ""      # optional friendly name

    @property
    def display(self) -> str:
        return self.label or self.policy


@dataclass
class Config:
    host: str = ""
    port: int = 443
    verify_tls: bool = False
    timeout: int = 10
    rules: list[Rule] = field(default_factory=list)
    # Only used if the keyring is unavailable
    token_fallback: str = ""

    # ---------------------------------------------------------------- io
    @classmethod
    def load(cls) -> "Config":
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, ValueError):
            return cls()
        cfg = cls(
            host=str(raw.get("host", "")),
            port=int(raw.get("port", 443) or 443),
            verify_tls=bool(raw.get("verify_tls", False)),
            timeout=int(raw.get("timeout", 10) or 10),
            token_fallback=str(raw.get("token", "")),
        )
        for r in raw.get("rules", []) or []:
            if isinstance(r, dict) and r.get("policy"):
                cfg.rules.append(Rule(str(r["policy"]), str(r.get("label", ""))))
        return cfg

    def save(self) -> None:
        os.makedirs(os.path.dirname(CONFIG_PATH), mode=0o700, exist_ok=True)
        data = {
            "host": self.host,
            "port": self.port,
            "verify_tls": self.verify_tls,
            "timeout": self.timeout,
            "rules": [asdict(r) for r in self.rules],
        }
        if self.token_fallback:
            data["token"] = self.token_fallback
        tmp = CONFIG_PATH + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, CONFIG_PATH)

    # ------------------------------------------------------------- token
    def get_token(self) -> str:
        tok = _keyring_get()
        if tok is not None:
            return tok
        return self.token_fallback

    def set_token(self, token: str) -> bool:
        """Store the token. Returns True if it went to the keyring."""
        if _keyring_set(token):
            self.token_fallback = ""
            return True
        self.token_fallback = token
        return False


# ------------------------------------------------------------- libsecret
_SCHEMA = None


def _secret():
    global _SCHEMA
    try:
        import gi
        gi.require_version("Secret", "1")
        from gi.repository import Secret
    except (ImportError, ValueError):
        return None, None
    if _SCHEMA is None:
        _SCHEMA = Secret.Schema.new(
            "io.github.fgtdfc.FgtDfc", Secret.SchemaFlags.NONE,
            {"account": Secret.SchemaAttributeType.STRING})
    return Secret, _SCHEMA


_ATTRS = {"account": "api-token"}


def _keyring_get() -> str | None:
    Secret, schema = _secret()
    if not Secret:
        return None
    try:
        return Secret.password_lookup_sync(schema, _ATTRS, None)
    except Exception:  # noqa: BLE001 – no keyring daemon, locked, etc.
        return None


def _keyring_set(token: str) -> bool:
    Secret, schema = _secret()
    if not Secret:
        return False
    try:
        if not token:
            Secret.password_clear_sync(schema, _ATTRS, None)
            return True
        return bool(Secret.password_store_sync(
            schema, _ATTRS, Secret.COLLECTION_DEFAULT,
            "FortiGate Dynamic Firewall Control API token", token, None))
    except Exception:  # noqa: BLE001
        return False
