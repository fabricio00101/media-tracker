"""Utilidades de seguridad compartidas (redacción de secretos en logs)."""

import re

_URL_USERINFO_PATTERN = re.compile(
    r"(?i)\b(https?|redis|rediss)://[^/@\s]+@"
)
_BEARER_PATTERN = re.compile(r"(?i)(authorization\s*:\s*bearer\s+)\S+")
_JSON_SECRET_PATTERN = re.compile(
    r'(?i)("(?:api[_-]?key|access[_-]?token|refresh[_-]?token|token|password|'
    r'passwd|secret|client[_-]?secret|key)"\s*:\s*")([^"]*)(")'
)
_SECRET_ASSIGNMENT_PATTERN = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|token|password|"
    r"passwd|secret|client[_-]?secret|key)\b(\s*=\s*)"
    r'(?:"[^"]*"|\'[^\']*\'|[^&\s,}\]]+)'
)


def redact_secrets(text):
    """Enmascara credenciales comunes en URLs, headers, JSON y query strings."""
    redacted = str(text)
    redacted = _URL_USERINFO_PATTERN.sub(r"\1://***@", redacted)
    redacted = _BEARER_PATTERN.sub(r"\1***", redacted)
    redacted = _JSON_SECRET_PATTERN.sub(r"\1***\3", redacted)
    return _SECRET_ASSIGNMENT_PATTERN.sub(r"\1\2***", redacted)
