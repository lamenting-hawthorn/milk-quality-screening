"""Backend registry. ``build_backend(name)`` is what the API hook and the CLI use."""

from __future__ import annotations

from decision_layer.backends.base import Backend
from decision_layer.backends.jev import JevBackend
from decision_layer.backends.laya_backend import LayaBackend
from decision_layer.backends.pplx import PplxDeciderBackend
from decision_layer.backends.rule import RuleBackend

BACKENDS = {
    "rule": RuleBackend,
    "laya": LayaBackend,
    "pplx": PplxDeciderBackend,
    "jev": JevBackend,
}


def build_backend(name: str, **kwargs) -> Backend:
    try:
        cls = BACKENDS[name.strip().lower()]
    except KeyError:
        raise ValueError(f"unknown decision backend {name!r}; choose one of {sorted(BACKENDS)}") from None
    return cls(**kwargs)


__all__ = ["BACKENDS", "Backend", "JevBackend", "LayaBackend", "PplxDeciderBackend", "RuleBackend", "build_backend"]
