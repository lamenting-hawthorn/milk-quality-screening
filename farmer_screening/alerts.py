"""Alert policy: plain-language reason codes and a non-punitive action.

Actions are limited to "re-test" and "send lab sample". There is deliberately no
"reject" action anywhere in this package.
"""

from __future__ import annotations

from farmer_screening.schema import DISCLAIMER

ACTIONS = ("re-test", "send lab sample")

SNF_CAVEAT = "SNF is usually computed by the analyser from fat and CLR, so low SNF and low CLR are not independent confirmations."


def _pct(p: float) -> str:
    return f"{abs(p) * 100:.0f}%"


def build_alert(
    *, society_id, farmer_id, date, score, rank, pct, z, D, R, cusum, cold_start, n_obs,
    recent_flag_days, society_shift, society_msg, cfg,
) -> dict:  # fmt: skip
    """Assemble one alert row. ``pct``/``z`` are indexed (fat, snf, clr, vol, ratio)."""
    fat, snf, clr, vol, ratio = (float(v) for v in pct)
    codes: list[str] = []
    parts: list[str] = []
    usual = "this farmer's usual for this season"
    low_fat, low_snf = fat <= -0.03, snf <= -0.03
    vol_up = vol >= 0.05
    if low_fat and low_snf:
        parts.append(f"fat and SNF both low ({_pct(fat)} and {_pct(snf)} below {usual})")
        codes.append("LOW_FAT_AND_SNF")
    elif low_fat:
        snf_state = (
            "about normal"
            if abs(snf) < 0.03
            else (f"{_pct(snf)} above usual" if snf > 0 else f"{_pct(snf)} below usual")
        )
        parts.append(f"fat {_pct(fat)} below {usual} while SNF is {snf_state}")
        codes.append("LOW_FAT_SNF_NOT_LOW")
    elif low_snf:
        parts.append(f"SNF {_pct(snf)} below {usual} with fat close to normal")
        codes.append("LOW_SNF")
    if clr <= -0.03 and (low_fat or low_snf):
        parts.append(f"CLR {_pct(clr)} below usual")
        codes.append("LOW_CLR")
    if vol_up:
        parts.append(f"volume up {_pct(vol)}")
        codes.append("VOLUME_UP")
    if not parts:
        parts.append("the combined pattern of today's readings is unusual for this farmer")
        codes.append("COMBINED_PATTERN")

    if low_fat and low_snf and vol_up:
        reading = "consistent with added water"
    elif low_fat and low_snf:
        reading = "consistent with added water, or with a feed/health change"
    elif low_fat and not low_snf and (R > D or snf > -0.01):
        reading = "fat is low relative to SNF: consistent with fat removal, or dilution with added solids"
    elif low_snf:
        reading = "can follow added water, feed change or analyser drift"
    else:
        reading = "cause not identifiable from routine readings"
    if low_fat and not low_snf and not (R > D or snf > -0.01):
        reading = "cause not identifiable from routine readings"

    persist = ""
    if cusum >= cfg.cusum_h * 0.9 and recent_flag_days >= 2:
        persist = f"; the pattern has built up over several days (flagged on {recent_flag_days} of the last 7 days)"
        codes.append("PERSISTENT")
    reason = "; ".join(parts) + " - " + reading + persist + "."
    if cold_start:
        reason += f" Limited history for this farmer ({n_obs} readings): compared mostly with the society norm."
        codes.append("COLD_START")
    if society_shift:
        reason += " A society-wide shift is also active today; this farmer stands out beyond it."
        codes.append("SOCIETY_SHIFT_ACTIVE")

    lab = (score >= cfg.lab_sample_score or recent_flag_days >= cfg.persistent_days) and not cold_start
    action = "send lab sample" if lab else "re-test"
    return {
        "society_id": society_id,
        "farmer_id": farmer_id,
        "date": date,
        "rank": rank,
        "score": round(score, 3),
        "action": action,
        "reason_codes": ";".join(codes),
        "reason": reason,
        "caveat": SNF_CAVEAT if ("LOW_FAT_AND_SNF" in codes or "LOW_SNF" in codes or "LOW_CLR" in codes) else "",
        "disclaimer": DISCLAIMER,
        "fat_vs_usual": round(fat, 4),
        "snf_vs_usual": round(snf, 4),
        "clr_vs_usual": round(clr, 4),
        "volume_vs_usual": round(vol, 4),
        "cold_start": cold_start,
        "society_shift_day": society_shift,
    }
