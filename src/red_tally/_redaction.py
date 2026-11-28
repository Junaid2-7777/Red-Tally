"""Remove connection details and known credentials from tool-facing evidence."""

import os
import re

_SECRET_ENV = (
    "AGNTID_ACCESS_TOKEN",
    "AGNTID_BOOTSTRAP_TOKEN",
    "OBS_WEBSOCKET_PASSWORD",
    "RED_TALLY_BRIDGE_TOKEN",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
)
_SENSITIVE_TEXT = re.compile(
    r"(?:https?|wss?)://[^\s<>]+|"
    r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|"
    r"(?i:Bearer\s+[A-Za-z0-9._~+/-]+=*)|"
    r"\bachr_bt_[0-9A-Fa-f]{48,}\b|"
    r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+|"
    r"[\x00-\x08\x0b-\x1f\x7f-\x9f]"
)


def redact_text(value: str | None) -> str | None:
    if not isinstance(value, str):
        return None
    for name in _SECRET_ENV:
        if secret := os.getenv(name):
            value = value.replace(secret, "[redacted]")
    return _SENSITIVE_TEXT.sub("[redacted]", value)[:500]
