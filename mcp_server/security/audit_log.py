"""Auth audit log: who connected, which tools they saw, called, or were denied.

Written to the console and to AUTH_LOG_FILE (default mcp_server/logs/auth.log).
"""
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

_DEFAULT_LOG_FILE = Path(__file__).resolve().parent.parent / "logs" / "auth.log"

# Keycloak's built-in roles, left out of log lines
_HIDDEN_ROLES = {"offline_access", "uma_authorization"}


def _build_logger() -> logging.Logger:
    log = logging.getLogger("orbiter.auth")
    log.setLevel(logging.INFO)
    log.propagate = False
    formatter = logging.Formatter("%(asctime)s [AUTH] %(message)s", "%Y-%m-%d %H:%M:%S")

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    log.addHandler(console)

    log_file = Path(os.getenv("AUTH_LOG_FILE", str(_DEFAULT_LOG_FILE)))
    try:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(log_file, maxBytes=5_000_000, backupCount=5, encoding="utf-8")
        file_handler.setFormatter(formatter)
        log.addHandler(file_handler)
    except OSError as e:
        log.warning("Could not open auth log file %s (%s); logging to console only", log_file, e)
    return log


audit = _build_logger()


def user_label(claims: dict | None) -> str:
    return (claims or {}).get("preferred_username", "anonymous")


def user_roles(claims: dict | None) -> list[str]:
    roles = (claims or {}).get("realm_access", {}).get("roles", [])
    return sorted(r for r in roles if r not in _HIDDEN_ROLES and not r.startswith("default-roles-"))
