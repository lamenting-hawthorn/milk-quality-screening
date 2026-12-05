"""JevBackend: optional cloud backend (Jev, TypeSafe AI). OFF BY DEFAULT.

> **Data leaves the union's servers.** Every request sends the case state (or, for text triage, the redacted message)
> to TypeSafe AI's hosted API. Case states contain no names or IDs, but they are still farmer-level milk-quality data,
> and free-text messages can contain names. Under India's DPDP Act 2023 that is a transfer to a processor that needs
> a lawful basis, a data-processing agreement and a decision on retention. Jev is hosted-only (no weights, no on-prem
> option), so there is no way to keep it inside the union. Two separate switches must both be set to use it:

    TYPESAFE_API_KEY=...                  # the credential
    DECISION_LAYER_ALLOW_CLOUD=1          # explicit acknowledgement that data leaves the union's servers

Wire format (from TypeSafe's public documentation and SDK; not exercised here because no API key was available):

    POST https://api.typesafe.ai/v1/systemone      Authorization: Bearer $TYPESAFE_API_KEY
    {"model": "jev-latest", "state": <str|object>, "questions": {id: {"type", "instructions", "criteria"}}}
    -> {"model": "jev-1.13.0", "answers": {id: {...}}, "usage": {...}}

Pin the model (``model="jev-1.13.0"``) once thresholds depend on its behaviour; the audit log records the version that
actually answered. Score questions accept 2-10 levels, which covers the 5-level priority question.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Callable, Sequence

from decision_layer.backends.base import Backend
from decision_layer.core import BackendError, DecisionRequest, DecisionResponse, answer_from_wire

API_KEY_ENV = "TYPESAFE_API_KEY"
ALLOW_ENV = "DECISION_LAYER_ALLOW_CLOUD"
DEFAULT_URL = "https://api.typesafe.ai/v1/systemone"


class JevBackend(Backend):
    name = "jev"
    sends_data_off_premises = True

    def __init__(
        self,
        *,
        model: str = "jev-latest",
        api_key: str | None = None,
        url: str = DEFAULT_URL,
        timeout: float = 20.0,
        transport: Callable[[dict], dict] | None = None,
    ):
        """``transport`` replaces the HTTP call (tests use a fake); it receives the JSON body, returns the JSON reply."""
        self.model = model
        self.url = url
        self.timeout = timeout
        self._api_key = api_key if api_key is not None else os.environ.get(API_KEY_ENV)
        self._transport = transport
        self._last_version = model

    def available(self) -> tuple[bool, str]:
        if os.environ.get(ALLOW_ENV) != "1":
            return False, f"disabled: farmer data would leave the union's servers; set {ALLOW_ENV}=1 to acknowledge"
        if self._transport is None and not self._api_key:
            return False, f"{API_KEY_ENV} is not set"
        return True, "ok (cloud: data leaves the union's servers)"

    def model_version(self) -> str:
        return self._last_version

    def _post(self, body: dict) -> dict:
        if self._transport is not None:
            return self._transport(body)
        req = urllib.request.Request(
            self.url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # noqa: S310 (fixed https URL)
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise BackendError(f"jev request failed: {exc!r}") from exc

    def _decide_many(self, requests: Sequence[DecisionRequest]) -> list[DecisionResponse]:
        ok, reason = self.available()
        if not ok:
            raise BackendError(f"jev unavailable: {reason}")
        out = []
        for req in requests:
            reply = self._post({"model": self.model, "state": req.state_text(), "questions": req.questions_wire()})
            self._last_version = str(reply.get("model", self.model))
            try:
                answers = {qid: answer_from_wire(q, reply["answers"][qid]) for qid, q in req.questions.items()}
            except KeyError as exc:
                raise BackendError(f"jev reply missing answer {exc}") from exc
            out.append(DecisionResponse(answers, self.name, self._last_version, meta={"usage": reply.get("usage", {})}))
        return out
