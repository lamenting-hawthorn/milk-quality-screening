from datetime import UTC, datetime, timedelta

import pytest

from milkline_web.security import CapabilityError, RateLimiter, sign_capability, verify_capability

KEY = "test-signing-key-with-at-least-thirty-two-bytes"


def valid_payload():
    now = datetime.now(UTC)
    return {
        "purpose": "CONTROLLED_RESAMPLE_DRAFT",
        "session_hash": "a" * 64,
        "session_generation": 1,
        "report_id": "facility-alpha-2026-04",
        "run_id": "run_example",
        "case_id": "case_example",
        "case_version": 1,
        "evidence_digest": "b" * 64,
        "proposal_digest": "c" * 64,
        "action": "CONTROLLED_RESAMPLE",
        "nonce": "nonce-example",
        "issued_at": now.isoformat(),
        "expires_at": (now + timedelta(minutes=10)).isoformat(),
    }


def test_valid_capability_round_trips():
    payload = valid_payload()

    assert verify_capability(sign_capability(payload, KEY), KEY) == payload


@pytest.mark.parametrize("payload", [None, [], "text", 4, {"expires_at": None}])
def test_signed_malformed_payload_fails_closed(payload):
    token = sign_capability(payload, KEY)

    with pytest.raises(CapabilityError):
        verify_capability(token, KEY)


@pytest.mark.parametrize(
    "change",
    [
        {"action": "RELEASE"},
        {"nonce": None},
        {"issued_at": "not-a-time"},
        {"session_generation": "1"},
        {"session_generation": True},
        {"case_version": False},
    ],
)
def test_invalid_capability_fields_fail_closed(change):
    payload = {**valid_payload(), **change}

    with pytest.raises(CapabilityError):
        verify_capability(sign_capability(payload, KEY), KEY)


def test_capability_lifetime_cannot_exceed_ten_minutes():
    payload = valid_payload()
    payload["expires_at"] = (datetime.now(UTC) + timedelta(days=365)).isoformat()

    with pytest.raises(CapabilityError, match="lifetime"):
        verify_capability(sign_capability(payload, KEY), KEY)


def test_capability_expiry_cannot_precede_issue_time():
    payload = valid_payload()
    payload["issued_at"] = (datetime.now(UTC) + timedelta(seconds=20)).isoformat()
    payload["expires_at"] = (datetime.now(UTC) + timedelta(seconds=10)).isoformat()

    with pytest.raises(CapabilityError, match="lifetime"):
        verify_capability(sign_capability(payload, KEY), KEY)


def test_capability_issue_time_cannot_exceed_clock_skew():
    payload = valid_payload()
    payload["issued_at"] = (datetime.now(UTC) + timedelta(minutes=5)).isoformat()
    payload["expires_at"] = (datetime.now(UTC) + timedelta(minutes=6)).isoformat()

    with pytest.raises(CapabilityError, match="lifetime"):
        verify_capability(sign_capability(payload, KEY), KEY)


def test_capability_remains_valid_during_its_signed_lifetime():
    payload = valid_payload()
    now = datetime.now(UTC)
    payload["issued_at"] = (now - timedelta(minutes=5)).isoformat()
    payload["expires_at"] = (now + timedelta(minutes=5)).isoformat()

    assert verify_capability(sign_capability(payload, KEY), KEY) == payload


def test_expired_capability_fails_closed():
    payload = valid_payload()
    payload["issued_at"] = (datetime.now(UTC) - timedelta(minutes=9)).isoformat()
    payload["expires_at"] = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()

    with pytest.raises(CapabilityError, match="expired"):
        verify_capability(sign_capability(payload, KEY), KEY)


def test_tampered_capability_signature_fails_closed():
    token = sign_capability(valid_payload(), KEY)
    tampered = f"{token[:-1]}{'A' if token[-1] != 'A' else 'B'}"

    with pytest.raises(CapabilityError):
        verify_capability(tampered, KEY)


def test_rate_limiter_has_a_fixed_key_ceiling():
    limiter = RateLimiter()

    assert all(limiter.allow(f"key-{index}", 1) for index in range(4096))
    assert limiter.allow("one-key-too-many", 1) is False
