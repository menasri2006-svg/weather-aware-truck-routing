"""Shared outbound HTTP client: timeouts, one retry, typed errors, safe logging."""
from __future__ import annotations

import logging
import re
import time
from typing import Any, Optional

import requests
from django.conf import settings

logger = logging.getLogger("providers")
_session = requests.Session()
_SECRET_RE = re.compile(r"(access_token|apikey|api_key|key)=[^&]+", re.I)


class ProviderError(Exception):
    """An upstream provider failed. ``user_message`` is safe to show."""

    def __init__(
        self, provider: str, message: str, *, status: Optional[int] = None, user_message: str = "", code: str = ""
    ):
        super().__init__(f"{provider}: {message}")
        self.provider = provider
        self.status = status
        self.code = code
        self.user_message = user_message or f"The {provider} service is unavailable right now. Please retry."


class ProviderTimeout(ProviderError):
    pass


class ProviderRateLimited(ProviderError):
    pass


def redact(url: str) -> str:
    return _SECRET_RE.sub(r"\1=***", url)


def get_json(provider: str, url: str, params: Optional[dict] = None, *, retries: int = 1, timeout: Optional[float] = None) -> Any:
    timeout = timeout or settings.HTTP_TIMEOUT_S
    headers = {"User-Agent": settings.HTTP_USER_AGENT, "Accept": "application/json"}
    attempt = 0
    while True:
        started = time.monotonic()
        try:
            resp = _session.get(url, params=params, headers=headers, timeout=timeout)
        except requests.Timeout as exc:
            err: ProviderError = ProviderTimeout(provider, "timeout", user_message=f"{provider} timed out. Please retry.")
            err.__cause__ = exc
        except requests.RequestException as exc:
            err = ProviderError(provider, f"connection error: {type(exc).__name__}")
            err.__cause__ = exc
        else:
            elapsed = (time.monotonic() - started) * 1000
            logger.info("%s GET %s -> %s in %.0f ms", provider, redact(resp.url)[:200], resp.status_code, elapsed)
            if resp.status_code == 429:
                err = ProviderRateLimited(
                    provider, "rate limited", status=429,
                    user_message=f"{provider} rate limit reached. Please wait a minute and retry.",
                )
            elif resp.status_code >= 500:
                err = ProviderError(provider, f"HTTP {resp.status_code}", status=resp.status_code)
            else:
                try:
                    payload = resp.json()
                except ValueError as exc:
                    raise ProviderError(provider, "invalid JSON response", status=resp.status_code) from exc
                if resp.status_code >= 400:
                    body = payload if isinstance(payload, dict) else {}
                    reason = body.get("message") or body.get("reason")
                    raise ProviderError(
                        provider, f"HTTP {resp.status_code}: {reason}", status=resp.status_code,
                        user_message=f"{provider} rejected the request: {reason or resp.status_code}",
                        code=str(body.get("code") or ""),
                    )
                return payload
        if attempt >= retries:
            logger.warning("%s request failed: %s", provider, err)
            raise err
        attempt += 1
        time.sleep(0.6 * attempt if not isinstance(err, ProviderRateLimited) else 1.5)
