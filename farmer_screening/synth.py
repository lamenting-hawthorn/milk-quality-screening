"""Realistic synthetic generator for one village dairy cooperative society (DCS).

Every farmer has a stable signature (fat, SNF, volume), a milk type, a lactation
curve, seasonal drift, shift effects and heavy-tailed noise. Fraud episodes and
whole-society events are injected on top, with ground-truth labels per record.

The generator is a *model of plausible behaviour written by the authors*, not a
fit to real AMCU data. Results measured on it say how the method behaves when
its assumptions hold; they are not field performance.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from farmer_screening.schema import clr_from, snf_from

FRAUD_KINDS = ("water", "water_solids", "skim")
SOCIETY_EVENT_KINDS = ("analyser_offset", "weather_feed")

# Level bins per fraud kind: water fraction of final volume, or fraction of fat removed.
LEVEL_BINS: dict[str, list[tuple[float, float]]] = {
    "water": [(0.03, 0.06), (0.06, 0.10), (0.10, 0.15), (0.15, 0.20)],
    "water_solids": [(0.03, 0.06), (0.06, 0.10), (0.10, 0.15), (0.15, 0.20)],
    "skim": [(0.10, 0.20), (0.20, 0.30), (0.30, 0.40)],
}


def level_label(lo: float, hi: float) -> str:
    return f"{round(lo * 100)}-{round(hi * 100)}%"


@dataclass(frozen=True)
class EpisodeSpec:
    kind: str
    n: int
    level_lo: float
    level_hi: float


@dataclass(frozen=True)
class SocietyEvent:
    kind: str  # analyser_offset | weather_feed
    start_day: int
    length: int
    fat_rel: float = 0.0  # relative change of reported fat
    clr_abs: float = 0.0  # absolute change of reported CLR (analyser_offset)
    volume_rel: float = 0.0  # relative change of volume (weather_feed)


def episodes_for_cells(per_cell: int, kinds=FRAUD_KINDS) -> tuple[EpisodeSpec, ...]:
    return tuple(EpisodeSpec(k, per_cell, lo, hi) for k in kinds for lo, hi in LEVEL_BINS[k])


def mixed_episodes(total: int, rng: np.random.Generator) -> tuple[EpisodeSpec, ...]:
    cells = [(k, lo, hi) for k in FRAUD_KINDS for lo, hi in LEVEL_BINS[k]]
    picks = rng.integers(0, len(cells), total)
    counts = np.bincount(picks, minlength=len(cells))
    return tuple(EpisodeSpec(k, int(n), lo, hi) for (k, lo, hi), n in zip(cells, counts) if n)


@dataclass
class SynthConfig:
    society_id: str = "DCS001"
    n_farmers: int = 200
    n_days: int = 244  # 1 Aug -> 31 Mar by default (covers the Oct-Mar flush)
    start: dt.date = dt.date(2025, 8, 1)
    seed: int = 0
    warmup_days: int = 45  # no fraud injected before this day
    milk_type_mix: tuple[float, float, float] = (0.45, 0.35, 0.20)  # cow, buffalo, mixed
    new_farmer_share: float = 0.08
    missing_rate: float = 0.04
    milk_type_reported_share: float = 0.85
    episodes: tuple[EpisodeSpec, ...] | None = None  # None -> mixed_episodes(n_mixed_episodes)
    n_mixed_episodes: int = 40
    society_events: tuple[SocietyEvent, ...] = field(default_factory=tuple)
    cheat_day_probability: float = 0.85


@dataclass
class SynthData:
    records: pd.DataFrame
    episodes: pd.DataFrame
    events: pd.DataFrame
    config: SynthConfig

    def screening_input(self) -> pd.DataFrame:
        """Canonical columns only, as a real loader would deliver them."""
        from farmer_screening.schema import CANONICAL_COLUMNS

        return self.records[CANONICAL_COLUMNS].copy()


def default_society_events(n_days: int) -> tuple[SocietyEvent, ...]:
    """One analyser calibration offset and one weather/feed shift, mid-season."""
    return (
        SocietyEvent("analyser_offset", start_day=int(n_days * 0.45), length=12, fat_rel=-0.05, clr_abs=-0.9),
        SocietyEvent("weather_feed", start_day=int(n_days * 0.75), length=10, fat_rel=-0.03, volume_rel=-0.06),
    )


def _ar1(rng, n, phi, sd, size=None):
    """Stationary AR(1) series; shape (n,) or (size, n)."""
    shape = (n,) if size is None else (size, n)
    innov = rng.normal(0, sd * np.sqrt(1 - phi**2), shape)
    out = np.zeros(shape)
    out[..., 0] = rng.normal(0, sd, shape[:-1]) if size is not None else rng.normal(0, sd)
    for t in range(1, n):
        out[..., t] = phi * out[..., t - 1] + innov[..., t]
    return out


def generate(config: SynthConfig | None = None) -> SynthData:
    cfg = config or SynthConfig()
    rng = np.random.default_rng(cfg.seed)
    F, D = cfg.n_farmers, cfg.n_days
    dates = pd.to_datetime([cfg.start + dt.timedelta(days=i) for i in range(D)])
    doy = dates.day_of_year.to_numpy()
    season = np.cos(2 * np.pi * (doy - 10) / 365.25)  # +1 at mid-January (flush peak)

    # --- farmer signatures -------------------------------------------------
    mtype = rng.choice(3, size=F, p=np.array(cfg.milk_type_mix) / sum(cfg.milk_type_mix))  # 0 cow 1 buf 2 mixed
    fat_mu = np.array([4.1, 6.9, 5.4])[mtype]
    fat_sd = np.array([0.35, 0.60, 0.50])[mtype]
    snf_mu = np.array([8.45, 9.25, 8.85])[mtype]
    snf_sd = np.array([0.17, 0.20, 0.20])[mtype]
    fat_base = np.clip(rng.normal(fat_mu, fat_sd), fat_mu * 0.78, fat_mu * 1.25)
    snf_base = np.clip(rng.normal(snf_mu, snf_sd), snf_mu - 0.45, snf_mu + 0.45)
    vol_peak = np.exp(rng.normal(np.log(6.5), 0.55, F))  # litres per shift at peak
    cv_fat = np.exp(rng.normal(np.log(0.035), 0.3, F))  # day-to-day biological variation
    cv_snf = np.exp(rng.normal(np.log(0.011), 0.25, F))
    cv_vol = np.exp(rng.normal(np.log(0.09), 0.3, F))
    lact_len = np.array([300, 330, 315])[mtype]
    dry_days = 45
    phase0 = rng.uniform(0, lact_len + dry_days)
    shift_fat = rng.normal(0.03, 0.01, F)  # evening fat is higher
    shift_vol = rng.normal(0.10, 0.03, F)  # morning volume is higher
    reported_type = rng.random(F) < cfg.milk_type_reported_share
    first_day = np.zeros(F, dtype=int)
    n_new = int(round(cfg.new_farmer_share * F))
    if n_new:
        new_idx = rng.choice(F, n_new, replace=False)
        first_day[new_idx] = rng.integers(10, max(11, D - 30), n_new)
        phase0[new_idx] = rng.uniform(0, 60, n_new)  # new members tend to appear fresh

    t = np.arange(D)[None, :]
    cycle = (lact_len + dry_days)[:, None]
    phase = (phase0[:, None] + t) % cycle
    dry = phase >= lact_len[:, None]
    frac = np.clip(phase / lact_len[:, None], 0, 1)
    wood = np.exp(0.25 * np.log(phase + 8) - 0.0045 * phase)
    wood = wood / np.exp(0.25 * np.log(55 + 8) - 0.0045 * 55)
    # --- society-wide drift (weather / feed), shared by every farmer ------------
    w_fat = _ar1(rng, D, 0.9, 0.008)
    w_snf = _ar1(rng, D, 0.9, 0.004)
    w_vol = _ar1(rng, D, 0.9, 0.03)
    # --- persistent farmer-level noise (feed, health) ----------------------------
    p_fat = _ar1(rng, D, 0.55, 1.0, size=F) * cv_fat[:, None]
    p_snf = _ar1(rng, D, 0.55, 1.0, size=F) * cv_snf[:, None]
    p_vol = _ar1(rng, D, 0.6, 1.0, size=F) * cv_vol[:, None]

    events = list(cfg.society_events)
    ev_rows = []
    ev_fat = np.zeros(D)
    ev_clr = np.zeros(D)
    ev_vol = np.zeros(D)
    ev_kind = np.full(D, "", dtype=object)
    for i, ev in enumerate(events):
        sl = slice(ev.start_day, min(D, ev.start_day + ev.length))
        ev_fat[sl] += ev.fat_rel
        ev_clr[sl] += ev.clr_abs
        ev_vol[sl] += ev.volume_rel
        ev_kind[sl] = ev.kind
        ev_rows.append(
            {
                "event_id": i,
                "society_id": cfg.society_id,
                "kind": ev.kind,
                "start_date": dates[ev.start_day].date(),
                "end_date": dates[min(D, ev.start_day + ev.length) - 1].date(),
                "fat_rel": ev.fat_rel,
                "clr_abs": ev.clr_abs,
                "volume_rel": ev.volume_rel,
            }
        )

    # --- fraud episodes ---------------------------------------------------------
    specs = cfg.episodes if cfg.episodes is not None else mixed_episodes(cfg.n_mixed_episodes, rng)
    busy = np.zeros((F, D), dtype=bool)  # farmer-days already in an episode
    ep_kind = np.full((F, D), "", dtype=object)
    ep_level = np.zeros((F, D))
    ep_id = np.full((F, D), -1, dtype=int)
    episode_meta = []
    eid = 0
    for spec in specs:
        for _ in range(spec.n):
            for _try in range(60):
                f = int(rng.integers(0, F))
                length = int(rng.integers(3, 15))
                lo_day = max(cfg.warmup_days, first_day[f] + 20)
                if lo_day >= D - length:
                    continue
                s = int(rng.integers(lo_day, D - length))
                if busy[f, max(0, s - 3) : s + length + 3].any() or dry[f, s : s + length].mean() > 0.3:
                    continue
                break
            else:
                continue
            level = float(rng.uniform(spec.level_lo, spec.level_hi))
            cheat = rng.random(length) < cfg.cheat_day_probability
            cheat[0] = True
            busy[f, max(0, s - 3) : s + length + 3] = True
            idx = s + np.flatnonzero(cheat)
            ep_kind[f, idx] = spec.kind
            ep_level[f, idx] = level
            ep_id[f, idx] = eid
            episode_meta.append(
                (eid, f, spec.kind, level, level_label(spec.level_lo, spec.level_hi), s, s + length - 1)
            )
            eid += 1

    # --- assemble per-shift records ---------------------------------------------
    analyser_bias_clr = rng.normal(0, 0.12)
    analyser_id = f"AMCU-{cfg.society_id}"
    shift_frames = []
    farmer_ids = np.array([f"F{cfg.society_id[-3:]}{i + 1:03d}" for i in range(F)])
    for s_idx, shift in enumerate(("M", "E")):
        sh_fat = 0.0 if s_idx == 0 else 1.0
        fat_t = (
            fat_base[:, None]
            * (1 + 0.05 * season[None, :])
            * (1 + 0.10 * (frac - 0.5))
            * (
                1
                + w_fat[None, :]
                + sh_fat * shift_fat[:, None]
                + ev_fat[None, :] * (ev_kind[None, :] == "weather_feed")
            )
            * np.exp(p_fat + rng.standard_t(6, (F, D)) * 0.02)
        )
        snf_t = (
            snf_base[:, None]
            * (1 + 0.015 * season[None, :])
            * (1 + 0.02 * (frac - 0.5))
            * (1 + w_snf[None, :] - 0.002 * sh_fat)
            * np.exp(p_snf + rng.standard_t(6, (F, D)) * 0.006)
        )
        vol = (
            vol_peak[:, None]
            * wood
            * (1 + 0.15 * season[None, :])
            * (
                1
                + w_vol[None, :]
                + ev_vol[None, :] * (ev_kind[None, :] == "weather_feed")
                + (1 - sh_fat) * shift_vol[:, None]
                - 0.5 * shift_vol[:, None]
            )
            * np.exp(p_vol + rng.standard_t(6, (F, D)) * 0.05)
        )
        # fraud applied to the true milk before the analyser sees it
        is_water = (ep_kind == "water") | (ep_kind == "water_solids")
        shift_cheat = rng.random((F, D)) < 0.97  # almost always both shifts on a cheat day
        lvl = ep_level * (1 + rng.uniform(-0.1, 0.1, (F, D)))
        water = np.where(is_water & shift_cheat, lvl, 0.0)
        skim = np.where((ep_kind == "skim") & shift_cheat, lvl, 0.0)
        snf_orig = snf_t.copy()
        fat_t = fat_t * (1 - water) * (1 - skim)
        snf_t = np.where(
            ep_kind == "water_solids",
            np.where(shift_cheat, snf_orig * rng.normal(1.0, 0.01, (F, D)), snf_t),
            snf_t * (1 - water),
        )
        snf_t = np.where(skim > 0, snf_t * (1 + 0.1 * skim), snf_t)
        vol = vol / (1 - water) * (1 - 0.1 * skim)
        clr_t = clr_from(snf_t, fat_t)
        fraud_flag = (water > 0) | (skim > 0)
        # analyser measurement
        clr_m = (
            clr_t
            + analyser_bias_clr
            + rng.normal(0, 0.15, (F, D))
            + ev_clr[None, :] * (ev_kind[None, :] == "analyser_offset")
        )
        fat_m = fat_t * (1 + ev_fat[None, :] * (ev_kind[None, :] == "analyser_offset")) + rng.normal(0, 0.04, (F, D))
        fat_r = np.round(np.clip(fat_m, 0.5, 14), 1)
        clr_r = np.round(clr_m, 1)
        snf_r = np.round(snf_from(clr_r, fat_r), 2)
        vol_r = np.round(np.clip(vol, 0.3, None), 1)

        present = (~dry) & (np.arange(D)[None, :] >= first_day[:, None]) & (rng.random((F, D)) > cfg.missing_rate)
        # farmers occasionally skip a few days in a row
        starts = rng.random((F, D)) < 0.004
        for k in range(1, 4):
            present[:, k:] &= ~starts[:, :-k]
        fi, di = np.nonzero(present)
        label = np.where(fraud_flag[fi, di], ep_kind[fi, di], "clean").astype(object)
        ev_here = ev_kind[di]
        label = np.where((label == "clean") & (ev_here != ""), ev_here, label)
        frame = pd.DataFrame(
            {
                "society_id": cfg.society_id,
                "farmer_id": farmer_ids[fi],
                "date": dates[di],
                "shift": shift,
                "quantity_l": vol_r[fi, di],
                "fat_pct": fat_r[fi, di],
                "snf_pct": snf_r[fi, di],
                "clr": clr_r[fi, di],
                "milk_type": np.where(reported_type[fi], np.array(["cow", "buffalo", "mixed"])[mtype[fi]], None),
                "analyser_id": analyser_id,
                "truth_label": label,
                "truth_level": np.where(fraud_flag[fi, di], lvl[fi, di], 0.0),
                "truth_episode_id": np.where(fraud_flag[fi, di], ep_id[fi, di], -1),
                "truth_is_fraud": fraud_flag[fi, di],
                "truth_society_event": ev_here != "",
                "truth_true_milk_type": np.array(["cow", "buffalo", "mixed"])[mtype[fi]],
            }
        )
        shift_frames.append(frame)
    records = pd.concat(shift_frames, ignore_index=True)
    records = records.sort_values(["date", "farmer_id", "shift"]).reset_index(drop=True)

    ep_rows = []
    if episode_meta:
        fraud_rows = records[records["truth_is_fraud"]]
        grouped = fraud_rows.groupby("truth_episode_id")["date"].agg(["min", "max", "count"])
        for e, f, kind, level, lbl, s, e_end in episode_meta:
            if e not in grouped.index:
                continue
            row = grouped.loc[e]
            ep_rows.append(
                {
                    "episode_id": e,
                    "society_id": cfg.society_id,
                    "farmer_id": farmer_ids[f],
                    "kind": kind,
                    "level": level,
                    "level_bin": lbl,
                    "start_date": row["min"],  # first realised fraudulent record
                    "end_date": row["max"],
                    "n_records": int(row["count"]),
                }
            )
    episodes = pd.DataFrame(
        ep_rows,
        columns=[
            "episode_id",
            "society_id",
            "farmer_id",
            "kind",
            "level",
            "level_bin",
            "start_date",
            "end_date",
            "n_records",
        ],
    )
    return SynthData(records, episodes, pd.DataFrame(ev_rows), cfg)
