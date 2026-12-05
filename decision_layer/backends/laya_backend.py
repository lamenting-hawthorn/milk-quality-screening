"""LayaBackend: the default on-premises model backend.

Laya (Convai Innovations, PyPI ``laya``, Apache-2.0) is a non-autoregressive "System One" decision model: one forward
pass answers typed choice / score / noul questions with probabilities. The classic encoder checkpoints live in the
Hugging Face repo ``convaiinnovations/laya`` (root = English, ``typed-decisions/``, ``multilingual/``) and run on CPU.

API used (laya 0.5.12, verified against the installed package):

    agent = laya.Agent("convaiinnovations/laya", subfolder="typed-decisions", device="cpu", revision=None)
    results = agent.predict_batch(states, questions, batch_size=8)   # list of {"answers": {qid: {...}}, "usage": {...}}

* case questions use ``typed-decisions`` (fine-tuned for choice/score/noul workflows);
* free text (English / Hindi / Gujarati) uses ``multilingual``.

Weights are downloaded once from the Hub and cached; afterwards inference runs fully offline. For an air-gapped union
server, download the repo once, copy it, and pass ``checkpoint="/path/to/laya"`` (or set ``HF_HUB_OFFLINE=1``).
``laya.Agent(vegaml=...)`` (a frozen 0.8B-27B reader with conformal sets and a ``route`` field) is supported through
``vegaml=`` but has not been exercised here; its answers carry ``route`` / ``abstain`` in ``Answer.meta`` and the safety
policy escalates on ``route == "review"``.
"""

from __future__ import annotations

import importlib.util
import threading
import warnings
from typing import Any, Mapping, Sequence

from decision_layer.backends.base import Backend, group_by_questions
from decision_layer.core import Answer, BackendError, DecisionRequest, DecisionResponse, answer_from_wire

DEFAULT_REPO = "convaiinnovations/laya"
SUBFOLDERS = {"case": "typed-decisions", "text": "multilingual"}


class LayaBackend(Backend):
    name = "laya"

    def __init__(
        self,
        checkpoint: str = DEFAULT_REPO,
        *,
        subfolders: Mapping[str, str] | None = None,
        device: str | None = "cpu",
        revision: str | None = None,
        token: str | None = None,
        batch_size: int = 8,
        vegaml: str | bool | None = None,
        agents: Mapping[str, Any] | None = None,
    ):
        """``agents`` injects pre-built ``{"case": agent, "text": agent}`` objects (tests use fakes)."""
        self.checkpoint = checkpoint
        self.subfolders = dict(SUBFOLDERS, **(subfolders or {}))
        self.device = device
        self.revision = revision
        self.token = token
        self.batch_size = batch_size
        self.vegaml = vegaml
        self._agents: dict[str, Any] = dict(agents or {})
        self._injected = bool(agents)
        self._lock = threading.Lock()
        self.load_warnings: list[str] = []

    # ------------------------------------------------------------------ availability / loading
    def available(self) -> tuple[bool, str]:
        if self._injected:
            return True, "ok (injected agents)"
        for module in ("laya", "torch"):
            if importlib.util.find_spec(module) is None:
                return False, f"python package {module!r} is not installed (pip install 'milk-quality-screening[decision-layer]')"
        return True, "ok (weights are downloaded from the Hugging Face Hub on first use unless the checkpoint is local)"

    def _agent(self, kind: str):
        with self._lock:
            if kind in self._agents:
                return self._agents[kind]
            ok, reason = self.available()
            if not ok:
                raise BackendError(f"laya backend unavailable: {reason}")
            import laya

            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                try:
                    if self.vegaml:
                        agent = laya.Agent(vegaml=self.vegaml)
                    else:
                        agent = laya.Agent(
                            self.checkpoint,
                            subfolder=self.subfolders[kind],
                            device=self.device,
                            token=self.token,
                            revision=self.revision,
                        )
                except Exception as exc:  # download, memory, corrupt checkpoint ...
                    raise BackendError(f"could not load laya checkpoint ({kind}): {exc!r}") from exc
            self.load_warnings += [str(w.message) for w in caught]
            self._agents[kind] = agent
            return agent

    def model_version(self) -> str:
        try:
            import laya

            pkg = f"laya {laya.__version__}"
        except Exception:  # not installed (e.g. injected fakes)
            pkg = "laya"
        if self.vegaml:
            return f"{pkg} vegaml={self.vegaml}"
        parts = []
        for kind, sub in self.subfolders.items():
            if kind in self._agents:  # only checkpoints that have actually answered
                rev = getattr(self._agents[kind], "revision", None) or self.revision
                parts.append(f"{sub}@{str(rev)[:8] if rev else 'unpinned'}")
        return f"{pkg} {self.checkpoint} [{', '.join(parts) or 'not loaded'}]"

    # ------------------------------------------------------------------ inference
    def _decide_many(self, requests: Sequence[DecisionRequest]) -> list[DecisionResponse]:
        out: list[DecisionResponse | None] = [None] * len(requests)
        version = None
        for idxs in group_by_questions(requests).values():
            first = requests[idxs[0]]
            agent = self._agent("case" if first.kind == "case" else "text")
            states = [requests[i].state_text() for i in idxs]
            try:
                results = agent.predict_batch(states, first.questions_wire(), batch_size=self.batch_size)
            except Exception as exc:
                raise BackendError(f"laya inference failed: {exc!r}") from exc
            version = version or self.model_version()
            for i, result in zip(idxs, results):
                answers: dict[str, Answer] = {}
                for qid, q in requests[i].questions.items():
                    wire = result["answers"].get(qid)
                    if wire is None:
                        raise BackendError(f"laya returned no answer for {qid!r}")
                    ans = answer_from_wire(q, wire)
                    extra = {k: wire[k] for k in ("route", "abstain", "prediction_set", "unbound") if k in wire}
                    answers[qid] = Answer(ans.question_id, ans.qtype, ans.value, ans.probabilities, ans.confidence, extra)
                out[i] = DecisionResponse(
                    answers, self.name, version, meta={"usage": dict(result.get("usage", {}))}
                )
        return out  # type: ignore[return-value]
