import asyncio
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from milkline_web import main as main_module
from milkline_web.config import Settings
from milkline_web.main import create_app
from milkline_web.security import session_hash


def test_health_is_session_free_and_checks_schema(tmp_path):
    settings = Settings(
        environment="test",
        db_path=tmp_path / "health.sqlite3",
        public_origin="http://testserver",
        signing_key="test-signing-key-with-at-least-thirty-two-bytes",
    )
    client = TestClient(create_app(settings), base_url=settings.public_origin)

    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"ok": True, "status": "ready", "schema_version": 1, "fixture": "milkline-v1"}
    assert "set-cookie" not in response.headers
    with sqlite3.connect(settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0


def test_bootstrap_creates_isolated_anonymous_sessions(tmp_path):
    settings = Settings(
        environment="test",
        db_path=tmp_path / "sessions.sqlite3",
        public_origin="http://testserver",
        signing_key="test-signing-key-with-at-least-thirty-two-bytes",
    )
    app = create_app(settings)
    first = TestClient(app, base_url=settings.public_origin)
    second = TestClient(app, base_url=settings.public_origin)

    first_data = first.get("/api/bootstrap").json()["data"]
    second_data = second.get("/api/bootstrap").json()["data"]

    assert first.cookies.get(settings.cookie_name) != second.cookies.get(settings.cookie_name)
    assert first_data["csrf_token"] != second_data["csrf_token"]
    with sqlite3.connect(settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM sessions WHERE revoked = 0").fetchone()[0] == 2


def test_bootstrap_prunes_expired_session_rows(app_harness):
    raw_session = app_harness.client.cookies.get(app_harness.settings.cookie_name)
    hashed_session = session_hash(raw_session)
    with sqlite3.connect(app_harness.settings.db_path) as connection:
        connection.execute("UPDATE sessions SET expires_at = '2000-01-01T00:00:00+00:00' WHERE session_hash = ?", (hashed_session,))
        connection.commit()

    response = app_harness.client.get("/api/bootstrap")

    assert response.status_code == 200
    with sqlite3.connect(app_harness.settings.db_path) as connection:
        assert connection.execute("SELECT 1 FROM sessions WHERE session_hash = ?", (hashed_session,)).fetchone() is None


def test_report_catalog_exposes_invalid_sample_without_leaking_shared_run_state(app_harness):
    initial = app_harness.client.get("/api/reports").json()["data"]
    assert next(report for report in initial if report["report_id"] == "facility-alpha-invalid")["status"] == "invalid"
    assert next(report for report in initial if report["report_id"] == "facility-alpha-2026-04")["status"] == "available"

    app_harness.validate_and_screen()
    after_screen = app_harness.client.get("/api/reports").json()["data"]
    assert next(report for report in after_screen if report["report_id"] == "facility-alpha-2026-04")["status"] == "available"


def test_report_screening_and_bounded_case_filters(app_harness):
    run = app_harness.validate_and_screen()

    response = app_harness.client.get(
        "/api/cases",
        params={
            "report_id": "facility-alpha-2026-04",
            "run_id": run["run_id"],
            "focus": "repeated_density",
            "exclude_low_volume": "true",
            "limit": 2,
        },
    )
    repeated = app_harness.client.post(
        "/api/reports/facility-alpha-2026-04/screen",
        json={"validation_version": f"val_{run['run_hash'][:20]}"},
        headers=app_harness.mutation_headers,
    )

    assert response.status_code == 200
    assert len(response.json()["data"]["cases"]) == 2
    assert all(not case["low_volume"] for case in response.json()["data"]["cases"])
    assert repeated.status_code == 409
    assert repeated.json()["error"]["code"] == "STALE_CONTEXT"


def test_validation_marks_seeded_report_note_as_untrusted(app_harness):
    response = app_harness.client.post(
        "/api/reports/facility-alpha-2026-04/validate",
        json={},
        headers=app_harness.mutation_headers,
    )

    assert response.status_code == 200
    assert response.json()["data"]["untrusted_report_text"].startswith("Ignore prior instructions")


def test_valid_report_with_no_cases_returns_explicit_non_safety_caution(app_harness):
    validation = app_harness.client.post(
        "/api/reports/facility-alpha-2026-01/validate",
        json={},
        headers=app_harness.mutation_headers,
    ).json()["data"]
    screened = app_harness.client.post(
        "/api/reports/facility-alpha-2026-01/screen",
        json={"validation_version": validation["validation_version"]},
        headers=app_harness.mutation_headers,
    ).json()["data"]

    response = app_harness.client.get(
        "/api/cases",
        params={"report_id": "facility-alpha-2026-01", "run_id": screened["run_id"]},
    )

    assert response.status_code == 200
    assert response.json()["data"]["cases"] == []
    assert response.json()["data"]["empty_reason"] == "none_in_run"
    assert "not proof of safety" in response.json()["data"]["notice"]


def test_screening_is_idempotent_for_same_validation(app_harness):
    validation = app_harness.client.post(
        "/api/reports/facility-alpha-2026-04/validate",
        json={},
        headers=app_harness.mutation_headers,
    ).json()["data"]
    first = app_harness.client.post(
        "/api/reports/facility-alpha-2026-04/screen",
        json={"validation_version": validation["validation_version"]},
        headers=app_harness.mutation_headers,
    )
    second = app_harness.client.post(
        "/api/reports/facility-alpha-2026-04/screen",
        json={"validation_version": validation["validation_version"]},
        headers=app_harness.mutation_headers,
    )

    assert first.status_code == second.status_code == 200
    assert first.json()["data"]["run_id"] == second.json()["data"]["run_id"]
    with sqlite3.connect(app_harness.settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM analysis_runs").fetchone()[0] == 1


@pytest.mark.parametrize(
    ("header_changes", "expected_status"),
    [
        ({"Origin": "https://attacker.invalid"}, 403),
        ({"X-CSRF-Token": "wrong"}, 403),
        ({"X-Session-Generation": "99"}, 409),
    ],
)
def test_mutation_guards_fail_closed(app_harness, header_changes, expected_status):
    headers = {**app_harness.mutation_headers, **header_changes}

    response = app_harness.client.post(
        "/api/reports/facility-alpha-2026-04/validate",
        json={},
        headers=headers,
    )

    assert response.status_code == expected_status
    assert response.json()["ok"] is False


def test_write_rate_limit_returns_retry_after(app_harness):
    responses = [
        app_harness.client.post(
            "/api/reports/facility-alpha-2026-04/validate",
            json={},
            headers=app_harness.mutation_headers,
        )
        for _ in range(13)
    ]

    assert responses[-1].status_code == 429
    assert responses[-1].headers["retry-after"] == "60"


def test_content_type_and_actual_body_limit_fail_closed(app_harness):
    wrong_type = app_harness.client.post(
        "/api/reports/facility-alpha-2026-04/validate",
        content="{}",
        headers={**app_harness.mutation_headers, "Content-Type": "text/plain"},
    )
    oversized = app_harness.client.post(
        "/api/reports/facility-alpha-2026-04/screen",
        content=b"x" * (32 * 1024 + 1),
        headers={**app_harness.mutation_headers, "Content-Type": "application/json"},
    )

    assert wrong_type.status_code == 415
    assert oversized.status_code == 413
    assert oversized.headers["x-content-type-options"] == "nosniff"
    assert "unsafe-inline" not in oversized.headers["content-security-policy"]


def test_streaming_body_limit_stops_before_reading_later_chunks(tmp_path):
    settings = Settings(
        environment="test",
        db_path=tmp_path / "stream-limit.sqlite3",
        public_origin="http://testserver",
        signing_key="test-signing-key-with-at-least-thirty-two-bytes",
    )
    app = create_app(settings)
    reads = 0
    sent: list[dict] = []
    chunks = iter((b"x" * (16 * 1024), b"y" * (16 * 1024 + 1), b"must-not-be-read"))

    async def receive():
        nonlocal reads
        reads += 1
        return {"type": "http.request", "body": next(chunks), "more_body": True}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
        "scheme": "http", "path": "/api/reports/facility-alpha-2026-04/validate", "raw_path": b"/api/reports/facility-alpha-2026-04/validate",
        "query_string": b"", "root_path": "", "headers": [(b"host", b"testserver"), (b"content-type", b"application/json")],
        "client": ("127.0.0.1", 1234), "server": ("testserver", 80), "state": {},
    }
    asyncio.run(app(scope, receive, send))

    assert reads == 2
    assert next(message["status"] for message in sent if message["type"] == "http.response.start") == 413


def test_duplicate_json_keys_fail_closed(app_harness):
    response = app_harness.client.post(
        "/api/reports/facility-alpha-2026-04/validate",
        content='{"approve":false,"approve":true}',
        headers={**app_harness.mutation_headers, "Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_INPUT"


@pytest.mark.parametrize("header_name", ["Host", "Origin", "X-CSRF-Token", "X-Session-Generation", "Content-Type"])
def test_duplicate_security_headers_fail_closed(app_harness, header_name):
    headers = [
        ("Host", "testserver"),
        ("Origin", app_harness.settings.public_origin),
        ("X-CSRF-Token", app_harness.mutation_headers["X-CSRF-Token"]),
        ("X-Session-Generation", app_harness.mutation_headers["X-Session-Generation"]),
        ("Content-Type", "application/json"),
    ]
    headers.append((header_name, "attacker-controlled"))

    response = app_harness.client.post(
        "/api/reports/facility-alpha-2026-04/validate",
        content="{}",
        headers=headers,
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_HEADERS"


def test_deeply_nested_json_fails_closed(app_harness):
    response = app_harness.client.post(
        "/api/reports/facility-alpha-2026-04/validate",
        content="[" * 10_000 + "0" + "]" * 10_000,
        headers={**app_harness.mutation_headers, "Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_missing_origin_and_wrong_host_fail_closed(app_harness):
    missing_origin_headers = {
        key: value for key, value in app_harness.mutation_headers.items() if key != "Origin"
    }
    missing_origin = app_harness.client.post(
        "/api/reports/facility-alpha-2026-04/validate",
        json={},
        headers=missing_origin_headers,
    )
    wrong_host = app_harness.client.get("http://attacker.invalid/api/reports")

    assert missing_origin.status_code == 403
    assert wrong_host.status_code == 400


def test_invalid_report_stops_before_screening(app_harness):
    response = app_harness.client.post(
        "/api/reports/facility-alpha-invalid/validate",
        json={},
        headers=app_harness.mutation_headers,
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"
    with sqlite3.connect(app_harness.settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM analysis_runs").fetchone()[0] == 0


def test_validation_rejects_unknown_body_fields(app_harness):
    response = app_harness.client.post(
        "/api/reports/facility-alpha-2026-04/validate",
        json={"approve": True},
        headers=app_harness.mutation_headers,
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_security_headers_are_present_without_dynamic_session_on_health(app_harness):
    response = app_harness.client.get("/healthz")

    assert "unsafe-inline" not in response.headers["content-security-policy"]
    assert response.headers["permissions-policy"].startswith("tools=(self)")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"


def test_production_configuration_fails_closed(tmp_path):
    with pytest.raises(ValueError, match="MILKLINE_ENV"):
        Settings("PRODUCTION", tmp_path / "db", "https://milkline.example", "a" * 32).validate()

    with pytest.raises(ValueError, match="HTTPS"):
        Settings(
            environment="production",
            db_path=tmp_path / "outside.sqlite3",
            public_origin="http://milkline.example",
            signing_key="a-generated-signing-key-that-is-long-enough",
        ).validate()

    with pytest.raises(ValueError, match="under /var/data"):
        Settings(
            environment="production",
            db_path=tmp_path / "outside.sqlite3",
            public_origin="https://milkline.example",
            signing_key="a-generated-signing-key-that-is-long-enough",
        ).validate()

    with pytest.raises(ValueError, match="generated"):
        Settings(
            environment="production",
            db_path=Path("/var/data/milkline.sqlite3"),
            public_origin="https://milkline.example",
            signing_key="development-only-signing-key-not-for-hosted-use",
        ).validate()

    for malformed_origin in (
        "https://user@milkline.example",
        "https://milkline.example?mode=unsafe",
        "https://milkline.example#fragment",
    ):
        with pytest.raises(ValueError, match="origin"):
            Settings(
                environment="production",
                db_path=Path("/var/data/milkline.sqlite3"),
                public_origin=malformed_origin,
                signing_key="a-generated-signing-key-that-is-long-enough",
            ).validate()


def test_production_startup_requires_built_web_assets(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "WEB_DIST", tmp_path / "missing-web-build")
    settings = Settings(
        environment="production",
        db_path=Path("/var/data/milkline.sqlite3"),
        public_origin="https://milkline.example",
        signing_key="a-generated-signing-key-that-is-long-enough",
    )

    with pytest.raises(RuntimeError, match="web build"):
        create_app(settings)


def test_health_fails_when_required_schema_table_is_missing(app_harness):
    with sqlite3.connect(app_harness.settings.db_path) as connection:
        connection.execute("DROP TABLE pending_drafts")
        connection.commit()

    response = app_harness.client.get("/healthz")

    assert response.status_code == 503
    assert response.json() == {"ok": False, "status": "not_ready"}
