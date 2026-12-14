"""Errors raised by provider adapters.

``retryable`` tells the fallback chain whether trying the same provider again
(after a pause) can help.
"""

from __future__ import annotations

import re


class ProviderError(Exception):
    retryable = False


class RateLimited(ProviderError):
    retryable = True

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class ServerError(ProviderError):
    retryable = True


class ProviderTimeout(ProviderError):
    retryable = True


class AuthError(ProviderError):
    """Key refused or free tier not available: the provider is skipped for the session."""


class BadRequest(ProviderError):
    body: str = ""  # response body with secrets removed


class JsonModeRejected(BadRequest):
    """The provider refused the model's own JSON. ``text`` is what the model wrote."""

    def __init__(self, message: str, text: str = ""):
        super().__init__(message)
        self.text = text


class RequestTooLarge(ProviderError):
    """The request can never fit in the provider's per-minute token limit."""


class CallLimitReached(ProviderError):
    """The per-session call limit was reached. Not retried, not skipped."""


class InvalidStructuredReply(ProviderError):
    """The reply still did not match the schema after the repair attempts."""


class AllProvidersFailed(ProviderError):
    def __init__(self, errors: list[tuple[str, str]]):
        detail = "; ".join(f"{label}: {msg}" for label, msg in errors) or "no provider available"
        super().__init__(f"all providers failed ({detail})")
        self.errors = errors


_DAILY = ("per day", "tpd", "rpd", "daily", "client-side limit")


def quota_used_up(exc: BaseException) -> bool:
    """True when a failure looks like a used-up daily free quota, not a short busy spell."""
    if isinstance(exc, RateLimited) and (exc.retry_after or 0) > 60:
        return True
    messages = [msg for _, msg in getattr(exc, "errors", [])] or [str(exc)]
    return any(word in msg.lower() for msg in messages for word in _DAILY)


def redact(text: str, secrets: list[str] | tuple[str, ...] = ()) -> str:
    """Hide secret values and account identifiers before a message is shown or stored."""
    for secret in secrets:
        if secret and len(secret) >= 8:
            text = text.replace(secret, "***")
    return re.sub(r"\borg_[A-Za-z0-9]+", "org_***", text)
