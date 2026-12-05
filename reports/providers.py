"""Pluggable LLM providers.

``LLMProvider.complete(system, user)`` returns text. Three adapters:

* :class:`TemplateProvider` - no model; the writer renders the deterministic templates directly.
* :class:`AnthropicProvider` - Anthropic Messages API (Claude). Key: ``ANTHROPIC_API_KEY``.
* :class:`OpenAICompatibleProvider` - any OpenAI-compatible ``/chat/completions`` endpoint (vLLM, Ollama, llama.cpp
  server, LM Studio, or a hosted service). Base URL: ``MQ_REPORT_OPENAI_BASE_URL`` (default is a *local* Ollama
  address so that nothing leaves the machine unless you point it elsewhere). Key: ``MQ_REPORT_OPENAI_API_KEY``
  (falls back to ``OPENAI_API_KEY``; local servers usually need none).

Keys are read from the environment only, never from files or arguments' defaults, and never logged. SDKs are
imported lazily (``pip install -e ".[llm]"``); a ready-made ``client=`` can be injected, which is how the tests use
fakes. DATA RESIDENCY: the prompt contains fact values for the selected report (society/farmer codes, dates,
counts, measurements). The Anthropic adapter sends them to Anthropic's API; a local OpenAI-compatible server keeps
them on the union's own machines. See ``docs/reports.md``.
"""

from __future__ import annotations

import os
from typing import Protocol, runtime_checkable

DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5-5"
DEFAULT_OPENAI_BASE_URL = "http://localhost:11434/v1"
PROVIDER_NAMES = ("template", "anthropic", "openai-compatible")


class ProviderError(RuntimeError):
    """Configuration or transport problem. The writer treats it like a rejected output and falls back."""


@runtime_checkable
class LLMProvider(Protocol):
    name: str
    model: str
    is_model: bool
    data_leaves_host: bool

    def complete(self, system: str, user: str) -> str: ...


class TemplateProvider:
    """No model. ``is_model`` is False so the writer renders deterministic templates; ``complete`` is never needed."""

    name = "template"
    model = "none"
    is_model = False
    data_leaves_host = False

    def complete(self, system: str, user: str) -> str:  # pragma: no cover - defensive
        raise ProviderError("TemplateProvider has no model; the writer uses templates directly")


class AnthropicProvider:
    name = "anthropic"
    is_model = True
    data_leaves_host = True

    def __init__(self, model: str | None = None, *, client=None, max_tokens: int = 2000, timeout: float = 60.0):
        self.model = model or os.environ.get("MQ_REPORT_ANTHROPIC_MODEL", DEFAULT_ANTHROPIC_MODEL)
        self.max_tokens = max_tokens
        self._timeout = timeout
        self._client = client

    def _get_client(self):
        if self._client is None:
            key = os.environ.get("ANTHROPIC_API_KEY")
            if not key:
                raise ProviderError("ANTHROPIC_API_KEY is not set")
            try:
                import anthropic
            except ImportError as exc:
                raise ProviderError("the 'anthropic' package is not installed: pip install -e '.[llm]'") from exc
            self._client = anthropic.Anthropic(api_key=key, timeout=self._timeout, max_retries=1)
        return self._client

    def complete(self, system: str, user: str) -> str:
        client = self._get_client()
        try:
            resp = client.messages.create(model=self.model, max_tokens=self.max_tokens, temperature=0,
                                          system=system, messages=[{"role": "user", "content": user}])
        except Exception as exc:  # SDK/network errors are provider-specific; the writer falls back
            raise ProviderError(f"Anthropic request failed: {type(exc).__name__}") from exc
        return "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text")


class OpenAICompatibleProvider:
    name = "openai-compatible"
    is_model = True

    def __init__(self, model: str | None = None, base_url: str | None = None, *, client=None, max_tokens: int = 2000,
                 timeout: float = 120.0):
        self.model = model or os.environ.get("MQ_REPORT_OPENAI_MODEL", "")
        self.base_url = base_url or os.environ.get("MQ_REPORT_OPENAI_BASE_URL", DEFAULT_OPENAI_BASE_URL)
        self.max_tokens = max_tokens
        self._timeout = timeout
        self._client = client

    @property
    def data_leaves_host(self) -> bool:
        from urllib.parse import urlparse

        host = (urlparse(self.base_url).hostname or "").lower()
        return host not in ("localhost", "127.0.0.1", "::1") and not host.endswith(".localhost")

    def _get_client(self):
        if self._client is None:
            if not self.model:
                raise ProviderError("set --model or MQ_REPORT_OPENAI_MODEL for the openai-compatible provider")
            try:
                import openai
            except ImportError as exc:
                raise ProviderError("the 'openai' package is not installed: pip install -e '.[llm]'") from exc
            key = os.environ.get("MQ_REPORT_OPENAI_API_KEY") or os.environ.get("OPENAI_API_KEY") or "not-needed"
            self._client = openai.OpenAI(base_url=self.base_url, api_key=key, timeout=self._timeout, max_retries=1)
        return self._client

    def complete(self, system: str, user: str) -> str:
        client = self._get_client()
        try:
            resp = client.chat.completions.create(
                model=self.model, temperature=0, max_tokens=self.max_tokens,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
        except Exception as exc:
            raise ProviderError(f"OpenAI-compatible request failed: {type(exc).__name__}") from exc
        return resp.choices[0].message.content or ""


def make_provider(name: str, *, model: str | None = None, base_url: str | None = None) -> LLMProvider:
    if name == "template":
        return TemplateProvider()
    if name == "anthropic":
        return AnthropicProvider(model)
    if name in ("openai-compatible", "openai"):
        return OpenAICompatibleProvider(model, base_url)
    raise ValueError(f"unknown provider {name!r}; choose one of {', '.join(PROVIDER_NAMES)}")
