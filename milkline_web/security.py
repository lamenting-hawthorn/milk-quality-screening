"""Session, CSRF, and signed draft-capability primitives."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from typing import Any

from milkline_web.engine_adapter import canonical_json


class CapabilityError(ValueError):
    """Raised when a draft capability is malformed, invalid, or expired."""


class RateLimiter:
    """Small single-process fixed-window limiter for the public demo."""

    def __init__(self):
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_seconds: int = 60) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            # ponytail: fixed key ceiling is enough for one public demo process; use a shared limiter if scaled out.
            if key not in self._events and len(self._events) >= 4096:
                for stale_key, stale_events in list(self._events.items()):
                    while stale_events and stale_events[0] < cutoff:
                        stale_events.popleft()
                    if not stale_events:
                        del self._events[stale_key]
                    if len(self._events) < 4096:
                        break
                if len(self._events) >= 4096:
                    return False
            events = self._events[key]
            while events and events[0] < cutoff:
                events.popleft()
            if len(events) >= limit:
                return False
            events.append(now)
            return True


def new_session_secret() -> str:
    return secrets.token_urlsafe(32)


def session_hash(raw_session: str) -> str:
    return hashlib.sha256(raw_session.encode("utf-8")).hexdigest()


def csrf_token(signing_key: str, raw_session: str, generation: int) -> str:
    message = f"csrf|{raw_session}|{generation}".encode("utf-8")
    return hmac.new(signing_key.encode("utf-8"), message, hashlib.sha256).hexdigest()


def secure_compare(left: str, right: str) -> bool:
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


def sign_capability(payload: dict[str, Any], signing_key: str) -> str:
    encoded_payload = _encode(canonical_json(payload).encode("utf-8"))
    signature = hmac.new(signing_key.encode("utf-8"), encoded_payload.encode("ascii"), hashlib.sha256).digest()
    return f"{encoded_payload}.{_encode(signature)}"


def verify_capability(token: str, signing_key: str) -> dict[str, Any]:
    try:
        encoded_payload, encoded_signature = token.split(".", 1)
        supplied_signature = _decode(encoded_signature)
        expected_signature = hmac.new(
            signing_key.encode("utf-8"), encoded_payload.encode("ascii"), hashlib.sha256
        ).digest()
        if not hmac.compare_digest(supplied_signature, expected_signature):
            raise CapabilityError("The draft capability signature is invalid.")
        payload = json.loads(_decode(encoded_payload))
        if not isinstance(payload, dict):
            raise CapabilityError("The draft capability payload is invalid.")
        required_strings = (
            "purpose",
            "session_hash",
            "report_id",
            "run_id",
            "case_id",
            "evidence_digest",
            "proposal_digest",
            "action",
            "nonce",
            "issued_at",
            "expires_at",
        )
        if any(not isinstance(payload.get(field), str) or not payload[field] for field in required_strings):
            raise CapabilityError("The draft capability fields are invalid.")
        if type(payload.get("session_generation")) is not int or type(payload.get("case_version")) is not int:
            raise CapabilityError("The draft capability version fields are invalid.")
        expires_value = payload.get("expires_at")
        if not isinstance(expires_value, str):
            raise CapabilityError("The draft capability expiry is invalid.")
        expires_at = datetime.fromisoformat(expires_value)
        issued_at = datetime.fromisoformat(payload["issued_at"])
    except (TypeError, ValueError, UnicodeDecodeError, json.JSONDecodeError) as error:
        if isinstance(error, CapabilityError):
            raise
        raise CapabilityError("The draft capability is malformed.") from error
    if payload.get("purpose") != "CONTROLLED_RESAMPLE_DRAFT":
        raise CapabilityError("The draft capability has the wrong purpose.")
    if payload.get("action") != "CONTROLLED_RESAMPLE":
        raise CapabilityError("The draft capability has the wrong action.")
    now = datetime.now(UTC)
    if issued_at.tzinfo is None or expires_at.tzinfo is None:
        raise CapabilityError("The draft capability timestamps require a timezone.")
    if expires_at <= now:
        raise CapabilityError("The draft capability has expired.")
    if (
        issued_at > now + timedelta(seconds=30)
        or expires_at <= issued_at
        or expires_at > issued_at + timedelta(minutes=10)
    ):
        raise CapabilityError("The draft capability lifetime is invalid.")
    return payload


def _encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    decoded = base64.b64decode(value + padding, altchars=b"-_", validate=True)
    if _encode(decoded) != value:
        raise ValueError("Non-canonical base64url value.")
    return decoded
