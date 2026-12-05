"""PplxDeciderBackend: optional GPU backend using perplexity-ai/pplx-decider-flash-v1.2 (Apache-2.0).

A Qwen3.5-4B-based decision model (choice / noul / score) distilled from the 27B decider. Requirements from the model
card: Python 3.12+, a CUDA GPU with about 9 GiB for BF16 weights plus working memory, and the repository's pinned
``requirements.txt`` (torch 2.14, transformers 5.17 ...). The model card says to authenticate with a Hugging Face token;
pass ``token=`` or set ``HF_TOKEN``.

The checkpoint ships its own Python package (``source/src/pplx_decider``) and loads through it:

    checkpoint = Path(snapshot_download("perplexity-ai/pplx-decider-flash-v1.2", revision=...))
    sys.path.insert(0, str(checkpoint / "source" / "src")); from pplx_decider import Decider
    decider = Decider.from_pretrained(checkpoint, device="cuda"); decider.decide([{"state": ..., "questions": ...}])

That means executing Python from the downloaded repository: pin ``revision`` to a commit you have reviewed.
The model card recommends one question per request for this model, so each question is sent as its own request
(``one_question_per_request=True``); answers are then independent of each other.

This adapter has not been run in the development sandbox (no CUDA GPU); it is tested against a fake ``decider``.
"""

from __future__ import annotations

import importlib.util
import os
import sys
import threading
from pathlib import Path
from typing import Any, Sequence

from decision_layer.backends.base import Backend
from decision_layer.core import Answer, BackendError, DecisionRequest, DecisionResponse, answer_from_wire

DEFAULT_REPO = "perplexity-ai/pplx-decider-flash-v1.2"


class PplxDeciderBackend(Backend):
    name = "pplx-decider"

    def __init__(
        self,
        repo: str = DEFAULT_REPO,
        *,
        device: str = "cuda",
        revision: str | None = None,
        token: str | None = None,
        fast: bool = False,
        one_question_per_request: bool = True,
        decider: Any = None,
        model_revision: str | None = None,
    ):
        """``decider`` injects an object with ``decide(list[request]) -> list[response]`` (tests use a fake)."""
        self.repo = repo
        self.device = device
        self.revision = revision
        self.token = token or os.environ.get("HF_TOKEN")
        self.fast = fast
        self.one_question_per_request = one_question_per_request
        self._decider = decider
        self._resolved_revision = model_revision
        self._lock = threading.Lock()

    def available(self) -> tuple[bool, str]:
        if self._decider is not None:
            return True, "ok (injected decider)"
        for module in ("torch", "huggingface_hub"):
            if importlib.util.find_spec(module) is None:
                return False, f"python package {module!r} is not installed"
        import torch

        if not torch.cuda.is_available() and self.device.startswith("cuda"):
            return False, "no CUDA GPU available (pplx-decider-flash needs about 9 GiB of GPU memory)"
        return True, "ok"

    def _load(self):
        with self._lock:
            if self._decider is not None:
                return self._decider
            ok, reason = self.available()
            if not ok:
                raise BackendError(f"pplx-decider unavailable: {reason}")
            try:
                from huggingface_hub import snapshot_download

                checkpoint = Path(snapshot_download(self.repo, revision=self.revision, token=self.token))
                src = str(checkpoint / "source" / "src")
                if src not in sys.path:
                    sys.path.insert(0, src)
                from pplx_decider import Decider  # type: ignore[import-not-found]

                self._resolved_revision = checkpoint.name  # snapshot directories are named by commit
                self._decider = Decider.from_pretrained(checkpoint, device=self.device, fast=self.fast)
            except Exception as exc:
                raise BackendError(f"could not load {self.repo}: {exc!r}") from exc
            return self._decider

    def model_version(self) -> str:
        rev = self._resolved_revision or self.revision or "unpinned"
        return f"{self.repo}@{str(rev)[:12]}"

    def _decide_many(self, requests: Sequence[DecisionRequest]) -> list[DecisionResponse]:
        decider = self._load()
        wire_requests: list[dict] = []
        owners: list[tuple[int, str]] = []  # (request index, question id) per wire request
        for i, req in enumerate(requests):
            qs = req.questions_wire()
            groups = [{qid: q} for qid, q in qs.items()] if self.one_question_per_request else [qs]
            for g in groups:
                wire_requests.append({"state": req.state_text(), "questions": g})
                owners.append((i, ",".join(g)))
        try:
            responses = decider.decide(wire_requests)
        except Exception as exc:
            raise BackendError(f"pplx-decider inference failed: {exc!r}") from exc
        answers: list[dict[str, Answer]] = [{} for _ in requests]
        for (i, _), resp in zip(owners, responses):
            for qid, wire in resp["answers"].items():
                answers[i][qid] = answer_from_wire(requests[i].questions[qid], wire)
        version = self.model_version()
        return [DecisionResponse(a, self.name, version) for a in answers]
