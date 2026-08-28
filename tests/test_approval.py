import concurrent.futures
import sqlite3

import pytest
from fastapi.testclient import TestClient

from milkline_web.security import session_hash
from milkline_web.service import DomainError, SessionContext


def _approval_payload(draft, human_decision="Collect one controlled resample on the next shift."):
    return {
        "capability": draft["capability"],
        "agent_proposal": draft["agent_proposal"],
        "human_decision": human_decision,
    }


def test_cancel_revokes_draft_and_creates_no_decision(app_harness):
    run = app_harness.validate_and_screen()
    case = app_harness.first_case(run["run_id"])
    draft = app_harness.draft(run["run_id"], case)

    canceled = app_harness.client.post(
        f"/api/cases/{case['case_id']}/draft/cancel",
        json={"capability": draft["capability"]},
        headers=app_harness.mutation_headers,
    )
    replay = app_harness.client.post(
        f"/api/cases/{case['case_id']}/approve",
        json=_approval_payload(draft),
        headers=app_harness.mutation_headers,
    )
    second_cancel = app_harness.client.post(
        f"/api/cases/{case['case_id']}/draft/cancel",
        json={"capability": draft["capability"]},
        headers=app_harness.mutation_headers,
    )

    assert canceled.status_code == 200
    assert canceled.json()["data"]["decision_recorded"] is False
    assert replay.status_code == 409
    assert second_cancel.status_code == 409
    with sqlite3.connect(app_harness.settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM case_decisions").fetchone()[0] == 0


def test_approval_is_exactly_once_and_returns_same_receipt(app_harness):
    run = app_harness.validate_and_screen()
    case = app_harness.first_case(run["run_id"])
    draft = app_harness.draft(run["run_id"], case)
    payload = _approval_payload(draft)

    first = app_harness.client.post(
        f"/api/cases/{case['case_id']}/approve",
        json=payload,
        headers=app_harness.mutation_headers,
    )
    second = app_harness.client.post(
        f"/api/cases/{case['case_id']}/approve",
        json=payload,
        headers=app_harness.mutation_headers,
    )

    assert first.status_code == second.status_code == 200
    assert first.json()["data"] == second.json()["data"]
    assert first.json()["data"]["approval_source"] == "BROWSER_CONFIRMATION"
    assert first.json()["data"]["actor_authenticated"] is False
    assert first.json()["data"]["report_id"] == "facility-alpha-2026-04"
    assert first.json()["data"]["run_id"] == run["run_id"]
    assert first.json()["data"]["period"] == "2026-04"
    assert first.json()["data"]["engine_version"] == run["engine_version"]
    assert first.json()["data"]["methodology_version"] == run["methodology_version"]
    assert first.json()["data"]["evidence_version"] == case["evidence_version"]
    assert first.json()["data"]["rule_ids"]
    with sqlite3.connect(app_harness.settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM case_decisions").fetchone()[0] == 1


def test_same_consumed_nonce_with_changed_wording_is_rejected(app_harness):
    run = app_harness.validate_and_screen()
    case = app_harness.first_case(run["run_id"])
    draft = app_harness.draft(run["run_id"], case)
    app_harness.client.post(
        f"/api/cases/{case['case_id']}/approve",
        json=_approval_payload(draft),
        headers=app_harness.mutation_headers,
    )
    changed = app_harness.client.post(
        f"/api/cases/{case['case_id']}/approve",
        json=_approval_payload(draft, "Different wording after the fact."),
        headers=app_harness.mutation_headers,
    )

    assert changed.status_code == 409
    assert changed.json()["error"]["code"] == "DRAFT_STALE"


def test_changed_case_evidence_makes_pending_draft_stale(app_harness):
    run = app_harness.validate_and_screen()
    case = app_harness.first_case(run["run_id"])
    draft = app_harness.draft(run["run_id"], case)
    with sqlite3.connect(app_harness.settings.db_path) as connection:
        connection.execute(
            "UPDATE review_cases SET evidence_digest = ? WHERE case_id = ?",
            ("changed-evidence", case["case_id"]),
        )
        connection.commit()

    response = app_harness.client.post(
        f"/api/cases/{case['case_id']}/approve",
        json=_approval_payload(draft),
        headers=app_harness.mutation_headers,
    )

    assert response.status_code == 409
    with sqlite3.connect(app_harness.settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM case_decisions").fetchone()[0] == 0


def test_changed_screening_engine_makes_pending_draft_stale(app_harness):
    run = app_harness.validate_and_screen()
    case = app_harness.first_case(run["run_id"])
    draft = app_harness.draft(run["run_id"], case)
    with sqlite3.connect(app_harness.settings.db_path) as connection:
        connection.execute(
            "UPDATE analysis_runs SET engine_version = ? WHERE run_id = ?",
            ("replacement-engine", run["run_id"]),
        )
        connection.commit()

    response = app_harness.client.post(
        f"/api/cases/{case['case_id']}/approve",
        json=_approval_payload(draft),
        headers=app_harness.mutation_headers,
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DRAFT_STALE"
    with sqlite3.connect(app_harness.settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM case_decisions").fetchone()[0] == 0


def test_cross_session_capability_and_receipt_are_isolated(app_harness):
    run = app_harness.validate_and_screen()
    case = app_harness.first_case(run["run_id"])
    draft = app_harness.draft(run["run_id"], case)
    other = TestClient(app_harness.client.app, base_url=app_harness.settings.public_origin)
    bootstrap = other.get("/api/bootstrap").json()["data"]
    other_headers = {
        "Origin": app_harness.settings.public_origin,
        "X-CSRF-Token": bootstrap["csrf_token"],
        "X-Session-Generation": str(bootstrap["session_generation"]),
    }

    cross_approve = other.post(
        f"/api/cases/{case['case_id']}/approve",
        json=_approval_payload(draft),
        headers=other_headers,
    )
    cross_receipt = other.get(
        f"/api/cases/{case['case_id']}/receipt",
        params={"report_id": "facility-alpha-2026-04", "run_id": run["run_id"]},
    )

    assert cross_approve.status_code == 409
    assert cross_receipt.status_code == 404


def test_concurrent_identical_approvals_create_one_row(app_harness):
    run = app_harness.validate_and_screen()
    case = app_harness.first_case(run["run_id"])
    draft = app_harness.draft(run["run_id"], case)
    raw_cookie = app_harness.client.cookies.get(app_harness.settings.cookie_name)

    def approve():
        client = TestClient(app_harness.client.app, base_url=app_harness.settings.public_origin)
        client.cookies.set(app_harness.settings.cookie_name, raw_cookie)
        return client.post(
            f"/api/cases/{case['case_id']}/approve",
            json=_approval_payload(draft),
            headers=app_harness.mutation_headers,
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(lambda _index: approve(), range(2)))

    assert [response.status_code for response in responses] == [200, 200]
    assert responses[0].json()["data"]["receipt_id"] == responses[1].json()["data"]["receipt_id"]
    with sqlite3.connect(app_harness.settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM case_decisions").fetchone()[0] == 1


def test_reset_revokes_old_cookie_and_removes_session_receipt(app_harness):
    run = app_harness.validate_and_screen()
    case = app_harness.first_case(run["run_id"])
    draft = app_harness.draft(run["run_id"], case)
    app_harness.client.post(
        f"/api/cases/{case['case_id']}/approve",
        json=_approval_payload(draft),
        headers=app_harness.mutation_headers,
    )
    before_reset = app_harness.client.get("/api/reports").json()["data"]
    assert next(report for report in before_reset if report["report_id"] == "facility-alpha-2026-04")["status"] == "screened"
    old_cookie = app_harness.client.cookies.get(app_harness.settings.cookie_name)

    reset = app_harness.client.post(
        "/api/demo/reset",
        json={"confirmation": "RESET_SYNTHETIC_DEMO"},
        headers=app_harness.mutation_headers,
    )
    replay_client = TestClient(app_harness.client.app, base_url=app_harness.settings.public_origin)
    replay_client.cookies.set(app_harness.settings.cookie_name, old_cookie)
    replay = replay_client.get("/api/reports")
    old_capability_on_new_session = app_harness.client.post(
        f"/api/cases/{case['case_id']}/approve",
        json=_approval_payload(draft),
        headers={
            "Origin": app_harness.settings.public_origin,
            "X-CSRF-Token": reset.json()["data"]["csrf_token"],
            "X-Session-Generation": str(reset.json()["data"]["session_generation"]),
        },
    )

    assert reset.status_code == 200
    assert replay.status_code == 401
    assert old_capability_on_new_session.status_code == 409
    assert next(report for report in reset.json()["data"]["reports"] if report["report_id"] == "facility-alpha-2026-04")["status"] == "available"
    reports = app_harness.client.get("/api/reports").json()["data"]
    assert next(report for report in reports if report["report_id"] == "facility-alpha-2026-04")["status"] == "available"
    with sqlite3.connect(app_harness.settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM case_decisions").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM sessions WHERE revoked = 1").fetchone()[0] == 1


def test_revoked_session_cannot_create_an_orphaned_draft(app_harness):
    run = app_harness.validate_and_screen()
    case = app_harness.first_case(run["run_id"])
    raw_cookie = app_harness.client.cookies.get(app_harness.settings.cookie_name)
    old_session = SessionContext(raw_cookie, session_hash(raw_cookie), app_harness.generation)
    runtime = app_harness.client.app.state.runtime
    assert runtime.database.reset_session(old_session.session_hash, old_session.generation, "replacement-session", 2)

    with pytest.raises(DomainError, match="browser session changed"):
        runtime.service.create_draft(
            old_session,
            "facility-alpha-2026-04",
            case["case_id"],
            run["run_id"],
            case["evidence_version"],
            "Collect one controlled resample.",
        )

    with sqlite3.connect(app_harness.settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM pending_drafts WHERE session_hash = ?", (old_session.session_hash,)).fetchone()[0] == 0


def test_direct_approval_without_capability_is_rejected(app_harness):
    run = app_harness.validate_and_screen()
    case = app_harness.first_case(run["run_id"])

    response = app_harness.client.post(
        f"/api/cases/{case['case_id']}/approve",
        json={"agent_proposal": "Try bypass", "human_decision": "Try bypass"},
        headers=app_harness.mutation_headers,
    )

    assert response.status_code == 422
    with sqlite3.connect(app_harness.settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM case_decisions").fetchone()[0] == 0
