"""Redact recognized credentials and sensitive identifiers from chat text."""

import re


def redact_sensitive_secrets(text: str) -> tuple[str, bool]:
    """Redact accidental passwords, PINs, OTPs, bearer tokens, API keys, cards, or SSNs."""
    redacted = re.sub(
        r"(?i)\b(password|passwd|pwd|passcode|pin|otp|mfa\s*code|secret|token|api[\s_-]*key)\b(\s+(?:is|was|:|=)\s+|\s*[:=]\s*)(\S+)",
        r"\1\2[REDACTED]",
        text,
    )
    redacted = re.sub(r"\b(gsk_[A-Za-z0-9]{12,}|sk-[A-Za-z0-9_-]{16,})\b", "[REDACTED_KEY]", redacted)
    redacted = re.sub(r"(?i)\bBearer\s+[A-Za-z0-9._-]{16,}\b", "Bearer [REDACTED]", redacted)
    redacted = re.sub(r"\b(?:\d{4}[ -]?){3}\d{1,4}\b", "[REDACTED_CARD]", redacted)
    redacted = re.sub(r"\b\d{3}-\d{2}-\d{4}\b", "[REDACTED_SSN]", redacted)
    return redacted, redacted != text
