"""Walk-forward farmer screening engine.

Days are processed strictly in date order. A farmer-day is scored against a
baseline built only from that farmer's *earlier* records; baselines are updated
after scoring. The one same-day input is the cross-section of the *other*
farmers of the same society on the same shift (the society common mode), which
is what lets the engine separate a one-farmer anomaly from a society-wide shift.
"""

from __future__ import annotations

import warnings
from collections import deque
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from farmer_screening.alerts import build_alert
from farmer_screening.loader import fill_missing_clr
from farmer_screening.multivariate import make_scorer
from farmer_screening.schema import CANONICAL_COLUMNS

METRICS = ("fat", "snf", "clr", "vol", "ratio")  # all on the log scale; ratio = log(fat/SNF)
MI = {m: i for i, m in enumerate(METRICS)}
FLOORS = np.array([0.020, 0.006, 0.008, 0.040, 0.020])  # minimum relative scatter per metric
GROUPS = ("cow", "buffalo", "mixed", "unknown")


def _leave_one_out_median(r: np.ndarray, est: np.ndarray, full_median: np.ndarray) -> np.ndarray:
    """Per-row common mode: median of the OTHER established rows (column-wise).

    Non-established rows are not in the pool, so they get the full median. An
    established row never contributes to its own correction, so a scored farmer
    cannot partly mask their own deviation.
    """
    out = np.broadcast_to(full_median, r.shape).copy()
    idx = np.flatnonzero(est)
    n = len(idx)
    if n < 3:
        return out
    pool = r[idx]  # (n, M)
    order = np.argsort(pool, axis=0, kind="stable")
    srt = np.take_along_axis(pool, order, axis=0)
    rank = np.empty_like(order)
    np.put_along_axis(rank, order, np.arange(n)[:, None] * np.ones_like(order), axis=0)
    m = n - 1

    def rest(j: int) -> np.ndarray:  # j-th value of the pool with each row's own value removed
        return np.where(j < rank, srt[j][None, :], srt[min(j + 1, n - 1)][None, :])

    if m % 2:
        loo = rest(m // 2)
    else:
        loo = 0.5 * (rest(m // 2 - 1) + rest(m // 2))
    out[idx] = loo
    return out


@dataclass(frozen=True)
class EngineConfig:
    half_life_obs: float = 21.0  # baseline half-life in observations per shift
    min_obs_established: int = 14  # observations before a farmer baseline is "established"
    min_obs_to_alert: int = 3  # below this a farmer is not scored at all
    min_established_for_prior: int = 8
    warmup_days: int = 14  # society must have this many days of history before alerting
    # rule score
    z_point: float = 5.0  # robust-z of a single-day pattern needed for an alert
    cusum_k: float = 1.25
    cusum_h: float = 8.0
    vol_weight: float = 0.0
    cold_start_penalty: float = 0.8
    # baseline protection
    freeze_z: float = 2.0  # pattern z (as used in the rule score) above which a day is not learned from
    max_freeze_days: int = 10
    # society check
    society_z: float = 5.0
    society_min_shift: tuple = (0.02, 0.01, 0.015)  # minimum relative move of fat, SNF, CLR to call a society shift
    society_ref_gap: int = 2  # days between the reference window and today
    society_ref_len: int = 21
    society_max_freeze_days: int = 14
    # multivariate
    mv_backend: str = "none"  # none | mahalanobis | iforest
    mv_z: float | None = None  # None -> the backend's own alert_z
    mv_refit_days: int = 7
    mv_min_rows: int = 600
    # alert policy
    cap_per_day: int = 5
    lab_sample_score: float = 1.5
    persistent_days: int = 3  # flagged on >= this many of the last 7 days -> lab sample
    seed: int = 0


@dataclass
class ScreeningResult:
    farmer_days: pd.DataFrame
    alerts: pd.DataFrame
    society_days: pd.DataFrame
    config: EngineConfig = field(default_factory=EngineConfig)


def _ew_params(cfg: EngineConfig) -> float:
    return 1 - 0.5 ** (1 / cfg.half_life_obs)


class ScreeningEngine:
    def __init__(self, config: EngineConfig | None = None):
        self.cfg = config or EngineConfig()

    def run(self, records: pd.DataFrame) -> ScreeningResult:
        missing = [c for c in CANONICAL_COLUMNS if c not in records.columns]
        if missing:
            raise ValueError(f"records missing canonical columns: {missing}")
        df = fill_missing_clr(records[CANONICAL_COLUMNS])
        fds, alerts, sdays = [], [], []
        for society_id, sub in df.groupby("society_id", sort=True):
            with warnings.catch_warnings():
                # days where a farmer has no record on a shift give all-NaN slices by design
                warnings.simplefilter("ignore", RuntimeWarning)
                fd, al, sd = _SocietyRun(society_id, sub, self.cfg).run()
            fds.append(fd)
            alerts.append(al)
            sdays.append(sd)
        farmer_days = pd.concat(fds, ignore_index=True) if fds else pd.DataFrame()
        alert_df = pd.concat(alerts, ignore_index=True) if alerts else pd.DataFrame()
        society_days = pd.concat(sdays, ignore_index=True) if sdays else pd.DataFrame()
        return ScreeningResult(farmer_days, alert_df, society_days, self.cfg)

    def with_config(self, **changes) -> ScreeningEngine:
        return ScreeningEngine(replace(self.cfg, **changes))


class _SocietyRun:
    def __init__(self, society_id, df: pd.DataFrame, cfg: EngineConfig):
        self.sid = society_id
        self.cfg = cfg
        self.df = df.sort_values(["date", "farmer_id", "shift"]).reset_index(drop=True)
        self.farmers = np.array(sorted(self.df["farmer_id"].unique()))
        self.fidx = {f: i for i, f in enumerate(self.farmers)}
        F, M = len(self.farmers), len(METRICS)
        self.F, self.M = F, M
        self.mu = np.zeros((F, 2, M))
        self.dev = np.zeros((F, 2, M))
        self.n = np.zeros((F, 2), dtype=int)
        self.group = np.full(F, 3, dtype=int)  # latest milk type seen so far (3 = unknown)
        self.fr = np.zeros(F, dtype=int)  # consecutive frozen days per farmer
        self.cus = np.zeros((F, 2))  # CUSUM of the dilution and ratio patterns
        self.recent = np.zeros((F, 7), dtype=bool)  # last 7 observed days flagged?
        self.soc_fr = 0
        self.soc_run = 0
        self.alpha_min = _ew_params(cfg)
        self.hist_pat: deque = deque(maxlen=30)  # (D_raw, R_raw) arrays of earlier days
        self.hist_cm: deque = deque(maxlen=cfg.society_ref_gap + cfg.society_ref_len)
        self.mv_buf: deque = deque(maxlen=30)
        self.mv = make_scorer(cfg.mv_backend, cfg.seed)
        self.mv_age = 10**6
        self.last_alert_day: dict[int, int] = {}

    # ------------------------------------------------------------------ helpers
    def _priors(self):
        """Group priors from established farmers only (no data from today)."""
        cfg = self.cfg
        est = self.n >= cfg.min_obs_established  # (F, 2)
        sigma_own = np.maximum(1.2533 * self.dev, FLOORS)
        out = {}
        for s in range(2):
            e_all = est[:, s]
            if e_all.sum() < cfg.min_established_for_prior:
                out[s] = None
                continue
            per_group = {}
            for g in range(4):
                sel = e_all & (self.group == g)
                if g == 3 or sel.sum() < 5:
                    sel = e_all  # pooled prior when a group is too small
                m = np.median(self.mu[sel, s], axis=0)
                between = np.maximum(1.4826 * np.median(np.abs(self.mu[sel, s] - m), axis=0), FLOORS * 0.5)
                within = np.median(sigma_own[sel, s], axis=0)
                per_group[g] = (m, between, within)
            out[s] = per_group
        return out

    def _expected(self, priors, s, fi):
        """Baseline mean and scatter for farmers fi on shift s (empirical-Bayes shrinkage)."""
        pr = priors[s]
        n = self.n[fi, s].astype(float)
        g = self.group[fi]
        pm = np.stack([pr[int(x)][0] for x in g])
        pb = np.stack([pr[int(x)][1] for x in g])
        pw = np.stack([pr[int(x)][2] for x in g])
        sig_own = np.maximum(1.2533 * self.dev[fi, s], FLOORS)
        n_eff = np.minimum(n, 2 / self.alpha_min - 1)[:, None]
        ws = (n / (n + 5.0))[:, None]
        within2 = ws * sig_own**2 + (1 - ws) * pw**2
        w = pb**2 / (pb**2 + within2 / np.maximum(n_eff, 1e-9))
        w = np.where(n_eff > 0, w, 0.0)
        mu_eff = w * self.mu[fi, s] + (1 - w) * pm
        var = within2 * (1 + 1 / np.maximum(n_eff, 1.0)) + (1 - w) * pb**2
        return mu_eff, np.sqrt(var), w

    # ----------------------------------------------------------------- main loop
    def run(self):
        cfg = self.cfg
        df = self.df
        farmer_rows, alert_rows, society_rows = [], [], []
        day_groups = df.groupby("date", sort=True)
        for day_no, (date, day) in enumerate(day_groups):
            fi = day["farmer_id"].map(self.fidx).to_numpy()
            si = (day["shift"].to_numpy() == "E").astype(int)
            x = np.full((self.F, 2, self.M), np.nan)
            lf, ls = np.log(day["fat_pct"].to_numpy()), np.log(day["snf_pct"].to_numpy())
            vals = np.column_stack(
                [lf, ls, np.log(day["clr"].to_numpy()), np.log(day["quantity_l"].to_numpy()), lf - ls]
            )
            x[fi, si] = vals
            present = ~np.isnan(x[:, :, 0])  # (F, 2)
            mt = day["milk_type"].to_numpy()
            for f, t in zip(fi, mt):
                if t in GROUPS[:3]:
                    self.group[f] = GROUPS.index(t)

            priors = self._priors()
            ready = day_no >= cfg.warmup_days and priors[0] is not None and priors[1] is not None
            r_adj = np.full((self.F, 2, self.M), np.nan)
            z = np.full((self.F, 2, self.M), np.nan)
            cm = np.zeros((2, self.M))
            cm_n = np.zeros(2, dtype=int)
            sigma_store = np.full((self.F, 2, self.M), np.nan)
            for s in range(2):
                rows = np.flatnonzero(present[:, s])
                if len(rows) == 0 or priors[s] is None:
                    continue
                mu_eff, sig_eff, _ = self._expected(priors, s, rows)
                r = x[rows, s] - mu_eff
                est = self.n[rows, s] >= cfg.min_obs_established
                cm_rows = np.broadcast_to(cm[s], r.shape)
                if est.sum() >= 10:
                    cm[s] = np.median(r[est], axis=0)
                    cm_n[s] = int(est.sum())
                    cm_rows = _leave_one_out_median(r, est, cm[s])
                r_adj[rows, s] = r - cm_rows
                z[rows, s] = np.clip((r - cm_rows) / sig_eff, -10, 10)
                sigma_store[rows, s] = sig_eff

            # ---- society-wide check (reference = older days, never today's own level)
            soc_flag, soc_msg, soc_z = False, "", np.zeros(3)
            cm_day = (
                np.nanmean(np.where(cm_n[:, None] > 0, cm, np.nan), axis=0)
                if (cm_n > 0).any()
                else np.full(self.M, np.nan)
            )
            if ready and not np.isnan(cm_day).any():
                hist = list(self.hist_cm)
                ref = hist[: max(0, len(hist) - cfg.society_ref_gap)]
                if len(ref) >= 7:
                    ref_a = np.array(ref)
                    center = np.median(ref_a, axis=0)
                    scale = np.maximum(
                        1.4826 * np.median(np.abs(ref_a - center), axis=0), np.array([0.004, 0.002, 0.003, 0.02, 0.004])
                    )
                    zz = (cm_day - center) / scale
                    soc_z = zz[:3]
                    big = np.abs(np.expm1(cm_day[:3] - center[:3])) >= np.array(cfg.society_min_shift)
                    soc_flag = bool(np.any((np.abs(zz[:3]) >= cfg.society_z) & big))
                    if soc_flag:
                        soc_msg = _society_message(cm_day - center)
            self.soc_run = self.soc_run + 1 if soc_flag else 0
            if not np.isnan(cm_day).any() and (not soc_flag or self.soc_run > cfg.society_max_freeze_days):
                # a flagged day never enters the reference, so a persistent shift stays flagged until it is
                # over - or until it has lasted longer than society_max_freeze_days and is treated as the new normal
                self.hist_cm.append(cm_day)

            # ---- farmer-day aggregation over shifts
            has = present.any(axis=1)
            with np.errstate(all="ignore"):
                zf = np.nanmean(z, axis=1)  # (F, M)
                rf = np.nanmean(r_adj, axis=1)
            scored = has & ready & ~np.isnan(zf[:, 0]) & (self.n.max(axis=1) >= cfg.min_obs_to_alert)
            D_raw = np.where(scored, -zf[:, 0] - zf[:, 1] + cfg.vol_weight * zf[:, 3], np.nan)
            R_raw = np.where(scored, -zf[:, 4], np.nan)
            D = R = np.full(self.F, np.nan)
            mv_z = np.zeros(self.F)
            if scored.any():
                D, R = self._standardise(D_raw, R_raw)
                if self.mv is not None:
                    mv_z = self._mv_score(zf, scored, day_no)
            rule_pts = np.nanmax(np.vstack([D, R]), axis=0) if scored.any() else np.full(self.F, np.nan)
            # CUSUM only advances on days the farmer was scored; resets after an alert.
            upd = scored
            self.cus[upd, 0] = np.maximum(0, self.cus[upd, 0] + np.nan_to_num(D[upd]) - cfg.cusum_k)
            self.cus[upd, 1] = np.maximum(0, self.cus[upd, 1] + np.nan_to_num(R[upd]) - cfg.cusum_k)
            cold = self.n.max(axis=1) < cfg.min_obs_established
            s_rule = np.where(scored, np.maximum(rule_pts / cfg.z_point, self.cus.max(axis=1) / cfg.cusum_h), 0.0)
            s_mv = np.where(scored & (self.mv is not None), mv_z / (cfg.mv_z or getattr(self.mv, "alert_z", 6.0)), 0.0)
            score = np.maximum(s_rule, s_mv) * np.where(cold, cfg.cold_start_penalty, 1.0)
            score = np.where(scored, score, 0.0)

            # ---- alert policy: rank, cap, explain
            elig = np.flatnonzero(scored & (score >= 1.0))
            order = elig[np.argsort(-score[elig], kind="stable")]
            chosen = order[: cfg.cap_per_day]
            flagged_today = scored & (np.nan_to_num(rule_pts) >= cfg.freeze_z)
            persistent = self.recent.sum(axis=1)
            for f in chosen:
                alert_rows.append(
                    build_alert(
                        society_id=self.sid,
                        farmer_id=self.farmers[f],
                        date=date,
                        score=float(score[f]),
                        rank=0,
                        pct=np.exp(rf[f]) - 1,
                        z=zf[f],
                        D=float(D[f]),
                        R=float(R[f]),
                        cusum=float(self.cus[f].max()),
                        cold_start=bool(cold[f]),
                        n_obs=int(self.n[f].max()),
                        recent_flag_days=int(persistent[f]) + int(flagged_today[f]),
                        society_shift=soc_flag,
                        society_msg=soc_msg,
                        cfg=cfg,
                    )
                )
                self.cus[f] = 0.0
            if len(chosen):
                n_new = len(chosen)
                for k, row in enumerate(alert_rows[-n_new:], start=1):
                    row["rank"] = k
                    row["n_alerts_that_day_eligible"] = int(len(elig))

            # ---- store farmer-day diagnostics (all scored farmer-days, for evaluation)
            idx = np.flatnonzero(scored)
            alerted = np.zeros(self.F, dtype=bool)
            alerted[chosen] = True
            if len(idx):
                farmer_rows.append(
                    pd.DataFrame(
                        {
                            "society_id": self.sid,
                            "farmer_id": self.farmers[idx],
                            "date": date,
                            "score": score[idx],
                            "score_rule": s_rule[idx],
                            "score_mv": s_mv[idx],
                            "dilution_z": D[idx],
                            "ratio_z": R[idx],
                            "cusum": self.cus[idx].max(axis=1),
                            "cold_start": cold[idx],
                            "eligible": score[idx] >= 1.0,
                            "alerted": alerted[idx],
                            "society_shift_day": soc_flag,
                        }
                    )
                )
            society_rows.append(
                {
                    "society_id": self.sid,
                    "date": date,
                    "n_records": int(len(day)),
                    "ready": bool(ready),
                    "cm_fat": cm_day[0],
                    "cm_snf": cm_day[1],
                    "cm_clr": cm_day[2],
                    "cm_vol": cm_day[3],
                    "z_fat": soc_z[0],
                    "z_snf": soc_z[1],
                    "z_clr": soc_z[2],
                    "society_shift": soc_flag,
                    "message": soc_msg,
                }
            )

            # ---- learn (after scoring): robust, with freezing of suspicious days
            self._update(x, present, scored, flagged_today, soc_flag, sigma_store)
            self.recent = np.roll(self.recent, -1, axis=1)
            self.recent[:, -1] = False
            self.recent[has, -1] = flagged_today[has]
            if scored.any():
                keep = scored & ~flagged_today
                self.hist_pat.append((D_raw[keep], R_raw[keep]))
                if self.mv is not None:
                    self.mv_buf.append(zf[keep][:, [0, 1, 2, 3]])
        farmer_days = pd.concat(farmer_rows, ignore_index=True) if farmer_rows else pd.DataFrame()
        alerts = pd.DataFrame(alert_rows)
        return farmer_days, alerts, pd.DataFrame(society_rows)

    # ------------------------------------------------------------------ pieces
    def _standardise(self, D_raw, R_raw):
        if len(self.hist_pat) < 3:
            sd_d = sd_r = 1.8
        else:
            d = np.concatenate([h[0] for h in self.hist_pat])
            r = np.concatenate([h[1] for h in self.hist_pat])
            sd_d = max(1.4826 * np.median(np.abs(d - np.median(d))), 0.6) if len(d) > 50 else 1.8
            sd_r = max(1.4826 * np.median(np.abs(r - np.median(r))), 0.6) if len(r) > 50 else 1.0
        return D_raw / sd_d, R_raw / sd_r

    def _mv_score(self, zf, scored, day_no):
        cfg = self.cfg
        self.mv_age += 1
        rows = sum(len(b) for b in self.mv_buf)
        if rows >= cfg.mv_min_rows and self.mv_age >= cfg.mv_refit_days:
            self.mv.fit(np.vstack(self.mv_buf))
            self.mv_age = 0
        out = np.zeros(self.F)
        idx = np.flatnonzero(scored)
        out[idx] = self.mv.score(zf[idx][:, [0, 1, 2, 3]])
        return out

    def _update(self, x, present, scored, flagged_today, soc_flag, sigma_store):
        cfg = self.cfg
        hold_all = soc_flag and self.soc_fr < cfg.society_max_freeze_days
        self.soc_fr = self.soc_fr + 1 if soc_flag else 0
        seen = present.any(axis=1)
        fl = flagged_today & seen
        self.fr[fl] += 1
        self.fr[seen & ~fl] = 0
        learn = seen & (~fl | (self.fr > cfg.max_freeze_days))
        if hold_all:
            learn = np.zeros_like(learn)
        for s in range(2):
            rows = np.flatnonzero(present[:, s] & learn)
            if len(rows) == 0:
                continue
            first = self.n[rows, s] == 0
            sig_own = np.maximum(1.2533 * self.dev[rows, s], FLOORS)
            old = self.mu[rows, s].copy()
            xc = np.clip(x[rows, s], old - 3 * sig_own, old + 3 * sig_own)
            xc = np.where(first[:, None], x[rows, s], xc)
            alpha = np.maximum(1.0 / (self.n[rows, s] + 1), self.alpha_min)[:, None]
            self.mu[rows, s] = old + alpha * (xc - old)
            absdev = np.abs(xc - old)
            init_dev = np.where(np.isnan(sigma_store[rows, s]), FLOORS / 1.2533, sigma_store[rows, s] / 1.2533 / 1.5)
            newdev = self.dev[rows, s] + alpha * (absdev - self.dev[rows, s])
            self.dev[rows, s] = np.where(first[:, None], init_dev, newdev)
            self.n[rows, s] += 1


def _society_message(delta: np.ndarray) -> str:
    names = ["fat", "SNF", "CLR"]
    parts = []
    for name, d in zip(names, delta[:3]):
        pct = (np.exp(d) - 1) * 100
        if abs(pct) >= 1.0:
            parts.append(f"{name} {abs(pct):.0f}% {'higher' if pct > 0 else 'lower'}")
    detail = ", ".join(parts) if parts else "composition"
    return (
        f"Most farmers moved together today ({detail} than their own usual). This looks like a society-wide "
        "cause (analyser calibration, feed, weather) rather than individual farmers: check the analyser against a "
        "reference sample first. Individual alerts today are measured after removing this common movement."
    )
