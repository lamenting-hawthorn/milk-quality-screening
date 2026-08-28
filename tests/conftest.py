from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient

from milkline_web.config import Settings
from milkline_web.main import create_app


@dataclass
class AppHarness:
    client: TestClient
    settings: Settings
    csrf: str
    generation: int

    @property
    def mutation_headers(self) -> dict[str, str]:
        return {
            "Origin": self.settings.public_origin,
            "X-CSRF-Token": self.csrf,
            "X-Session-Generation": str(self.generation),
        }

    def validate_and_screen(self) -> dict:
        validation = self.client.post(
            "/api/reports/facility-alpha-2026-04/validate",
            json={},
            headers=self.mutation_headers,
        )
        assert validation.status_code == 200, validation.text
        screened = self.client.post(
            "/api/reports/facility-alpha-2026-04/screen",
            json={"validation_version": validation.json()["data"]["validation_version"]},
            headers=self.mutation_headers,
        )
        assert screened.status_code == 200, screened.text
        return screened.json()["data"]

    def first_case(self, run_id: str) -> dict:
        response = self.client.get(
            "/api/cases",
            params={
                "report_id": "facility-alpha-2026-04",
                "run_id": run_id,
                "focus": "repeated_density",
                "exclude_low_volume": "true",
                "limit": 2,
            },
        )
        assert response.status_code == 200, response.text
        return response.json()["data"]["cases"][0]

    def draft(self, run_id: str, case: dict, reason: str = "Repeat collection under controlled conditions.") -> dict:
        response = self.client.post(
            f"/api/cases/{case['case_id']}/draft",
            params={"report_id": "facility-alpha-2026-04"},
            json={
                "run_id": run_id,
                "evidence_version": case["evidence_version"],
                "action": "controlled_resample",
                "reason": reason,
            },
            headers=self.mutation_headers,
        )
        assert response.status_code == 200, response.text
        return response.json()["data"]


@pytest.fixture
def app_harness(tmp_path):
    settings = Settings(
        environment="test",
        db_path=tmp_path / "milkline.sqlite3",
        public_origin="http://testserver",
        signing_key="test-signing-key-with-at-least-thirty-two-bytes",
    )
    client = TestClient(create_app(settings), base_url=settings.public_origin)
    bootstrap = client.get("/api/bootstrap")
    assert bootstrap.status_code == 200
    data = bootstrap.json()["data"]
    harness = AppHarness(client, settings, data["csrf_token"], data["session_generation"])
    yield harness
    client.close()

