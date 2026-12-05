"""The engine's own priority and next action for a case: the ceiling the decision layer may lower from.

The same mapping is the deterministic `RuleBackend`. It reads only the state dict (engine score, action and reason
codes), so it works offline and never depends on a model.
"""

from __future__ import annotations

from typing import Any, Mapping

#: farmer-engine score (1.0 = alert threshold) -> priority 2..5
_SCORE_BANDS = ((1.25, 2), (1.5, 3), (2.5, 4))
_SOCIETY_BASE = {"MONITOR": 1, "REVIEW": 3, "RESAMPLE": 4}


def engine_baseline(state: Mapping[str, Any]) -> tuple[int, str]:
    """(priority 1..5, next_action) implied by the engine's own output."""
    eng = state.get("engine", {})
    action = str(eng.get("action") or "re_test")
    if state.get("case_type") == "society_case":
        priority = _SOCIETY_BASE.get(str(eng.get("priority_label", "REVIEW")).upper(), 3)
        if state.get("scope") in {"FACILITY", "ROUTE"}:
            priority += 1  # a shared pattern touches several societies
        return min(priority, 5), action
    score = float(eng.get("score") or 0.0)
    priority = 5
    for bound, level in _SCORE_BANDS:
        if score < bound:
            priority = level
            break
    # The engine already discounts cold-start scores (x0.8) and only recommends a lab sample for persistent patterns,
    # so only PERSISTENT moves the band here.
    if "PERSISTENT" in eng.get("reason_codes", []):
        priority += 1
    return max(1, min(priority, 5)), action
