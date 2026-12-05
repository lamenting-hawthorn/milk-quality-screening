"""Report plans: which sections exist for a report type, which facts the model is offered, what is code-built.

A :class:`Plan` is computed from the fact table alone (no model). Sections are either ``llm`` (prose with
placeholders, written by the model or by a deterministic template) or ``code`` (tables built only from facts).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from reports.facts import FactTable

REPORT_TYPES = ("monthly", "case", "farmer", "manager")
MAX_TABLE_CASES = 10
MAX_PATTERN_ROWS = 8
FARMER_MAX_CHARS = 700
MANAGER_MAX_CHARS = 320


class ReportInputError(ValueError):
    """The supplied data cannot produce the requested report (for example a farmer notice without a farmer alert)."""


@dataclass
class Table:
    headers: list[str]
    rows: list[list[str]]  # cells may contain {{fact:ID}} placeholders


@dataclass
class SectionPlan:
    key: str
    title: str
    kind: str  # "llm" | "code" | "fixed"
    guidance: str = ""
    table: Table | None = None
    fixed_text: str = ""  # for kind == "fixed" (digit-free or placeholders only)
    require_caveat: bool = False
    required_refs: list[str] = field(default_factory=list)


@dataclass
class Plan:
    report_type: str
    lang: str
    title: str  # may contain placeholders
    view: FactTable  # the facts offered to the model for this report (and the only ones the validator allows)
    sections: list[SectionPlan]
    subject: str | None = None  # fact prefix of the case/alert the report is about
    farmer_facing: bool = False
    max_chars: int | None = None

    @property
    def llm_sections(self) -> list[SectionPlan]:
        return [s for s in self.sections if s.kind == "llm"]


GLOBAL_EXACT = (
    "period_year", "period_month", "period_label", "period_facility", "period_mode", "methodology_version",
    "records_processed", "societies_active", "facility_count", "signals_initial", "signals_final",
    "shared_event_case_count", "union_label", "farmer_alerts_count", "farmer_alerts_retest_count",
    "farmer_alerts_lab_sample_count", "alerts_open_items_count",
)
GLOBAL_PREFIXES = ("cases_", "category_", "pattern_", "drift_series", "drift_flagged", "lab_results_count", "lab_within",
                   "lab_outside", "lab_inconclusive", "alerts_status_", "alerts_severity_")


def _global_view(t: FactTable) -> FactTable:
    return t.subset(lambda k: k in GLOBAL_EXACT or k.startswith(GLOBAL_PREFIXES))


def _union(view: FactTable, t: FactTable, prefix: str | tuple[str, ...]) -> None:
    for k, f in t.facts.items():
        if k.startswith(prefix):
            view.facts.setdefault(k, f)


def _has(t: FactTable, *ids: str) -> bool:
    return all(i in t for i in ids)


def _ph(fid: str) -> str:
    return "{{fact:%s}}" % fid


def top_cases(t: FactTable, n: int = MAX_TABLE_CASES) -> list[str]:
    return list(t.cases[:n])  # table.cases is already sorted by priority then date


def _pattern_cases(t: FactTable) -> list[str]:
    return [p for p in t.cases if f"{p}_pattern_type" in t][:MAX_PATTERN_ROWS]


def _key_number_rows(t: FactTable) -> list[list[str]]:
    spec = [
        ("Collection records analysed", "records_processed"), ("Active societies", "societies_active"),
        ("Facilities", "facility_count"), ("Initial screening signals", "signals_initial"),
        ("Final record-level review candidates", "signals_final"), ("Shared-pattern review cases", "shared_event_case_count"),
        ("Review cases opened", "cases_total_count"), ("Cases at resample priority", "cases_resample_count"),
        ("Cases at review priority", "cases_review_count"), ("Cases at monitor priority", "cases_monitor_count"),
        ("Cases not yet closed", "cases_open_items_count"), ("Farmer-level alerts", "farmer_alerts_count"),
        ("Alerts at review severity", "alerts_severity_review_count"), ("Alerts not yet resolved", "alerts_open_items_count"),
        ("Analyser series with a drift flag", "drift_flagged_count"), ("Laboratory results received", "lab_results_count"),
    ]
    return [[label, _ph(fid)] for label, fid in spec if fid in t]


def plan_report(report_type: str, t: FactTable, lang: str = "en", subject: str | None = None) -> Plan:
    from reports import lang as L

    if report_type not in REPORT_TYPES:
        raise ReportInputError(f"unknown report type {report_type!r}; choose one of {', '.join(REPORT_TYPES)}")
    if lang not in L.LANGUAGES:
        raise ReportInputError(f"unknown language {lang!r}; choose one of {', '.join(L.LANGUAGES)}")
    if report_type in ("monthly", "case") and lang != "en":
        raise ReportInputError(f"the {report_type} report is available in English only (requested {lang}); "
                               "farmer notices and manager updates are available in en, hi and gu")
    return _PLANNERS[report_type](t, lang, subject)


# ------------------------------------------------------------------------------------------------ monthly
def _plan_monthly(t: FactTable, lang: str, subject: str | None) -> Plan:
    has_cases = "cases_total_count" in t
    has_alerts = "alerts_open_items_count" in t
    if not (has_cases or has_alerts or "records_processed" in t):
        raise ReportInputError("monthly report needs a bundle, review cases or DCS alerts")
    if "period_label" not in t:
        raise ReportInputError("monthly report needs a reporting period")
    view = _global_view(t)
    for p in top_cases(t):
        _union(view, t, p + "_")
    for p in _pattern_cases(t):
        _union(view, t, p + "_")
    _union(view, t, "drift_")
    _union(view, t, "facility_")
    secs: list[SectionPlan] = []
    secs.append(SectionPlan(
        "executive_summary", "Executive summary", "llm", require_caveat=True,
        guidance="Two to four sentences: period, volume screened, how many review cases and at which priority, how many "
                 "remain open, and one sentence on shared patterns or analyser drift if present.",
        required_refs=["fact:period_label"]))
    secs.append(SectionPlan("key_numbers", "Key numbers", "code",
                            table=Table(["Measure", "Value"], _key_number_rows(t))))
    if has_cases:
        rows = [["Resample", _ph("cases_resample_count")], ["Review", _ph("cases_review_count")],
                ["Monitor", _ph("cases_monitor_count")]]
        secs.append(SectionPlan("cases_by_priority", "Cases by priority", "code", table=Table(["Priority", "Cases"], rows)))
        tc = top_cases(t)
        if tc:
            rows = []
            for p in tc:
                rows.append([_ph(f"{p}_priority"), _ph(f"{p}_case_id"), _ph(f"{p}_society_name") if f"{p}_society_name" in t
                             else _ph(f"{p}_facility"), _ph(f"{p}_date") if f"{p}_date" in t else "",
                             _ph(f"{p}_category") if f"{p}_category" in t else "", _ph(f"{p}_status")])
            secs.append(SectionPlan("top_cases", "Highest-priority cases", "code",
                                    table=Table(["Priority", "Case ID", "Society / facility", "Date", "Category", "Status"], rows)))
    elif has_alerts:
        rows = [["Review", _ph("alerts_severity_review_count")], ["Watch", _ph("alerts_severity_watch_count")],
                ["Info", _ph("alerts_severity_info_count")]]
        secs.append(SectionPlan("alerts_by_severity", "Farmer alerts by severity", "code", table=Table(["Severity", "Alerts"], rows)))
    pc = _pattern_cases(t)
    pat_total = sum(int(t.value(f"pattern_{n}_count", 0)) for n in ("route_cluster", "common_mode_shift", "facility_cluster"))
    if pat_total > 0:
        rows = []
        for p in pc:
            rows.append([_ph(f"{p}_pattern_type"), _ph(f"{p}_vehicle") if f"{p}_vehicle" in t else "",
                         _ph(f"{p}_date") if f"{p}_date" in t else "",
                         _ph(f"{p}_societies_affected") if f"{p}_societies_affected" in t else "",
                         _ph(f"{p}_pct_flagged") if f"{p}_pct_flagged" in t else (
                             _ph(f"{p}_common_mode_shift_pct") if f"{p}_common_mode_shift_pct" in t else "")])
        secs.append(SectionPlan(
            "patterns", "Patterns: route clusters and common-mode shifts", "llm",
            guidance="Explain, in plain words, what route clusters and common-mode shifts are, how many were reported, and "
                     "that they are shared patterns for follow-up. Do not name a cause.",
            table=Table(["Pattern", "Vehicle", "Date", "Societies affected", "Share of active societies (%)"], rows)))
    elif has_cases:
        secs.append(SectionPlan("patterns", "Patterns: route clusters and common-mode shifts", "fixed",
                                fixed_text="No route cluster, common-mode shift or facility cluster was reported for this period."))
    if "drift_flagged_count" in t and int(t.value("drift_flagged_count", 0)) > 0:
        rows = []
        for p in t.meta.get("drift", []):
            rows.append([_ph(f"{p}_unit"), _ph(f"{p}_metric"),
                         _ph(f"{p}_bias_estimate") if f"{p}_bias_estimate" in t else "",
                         _ph(f"{p}_ci_low") if f"{p}_ci_low" in t else "", _ph(f"{p}_ci_high") if f"{p}_ci_high" in t else "",
                         _ph(f"{p}_detection_date") if f"{p}_detection_date" in t else ""])
        secs.append(SectionPlan(
            "analyser_drift", "Analyser calibration drift", "llm",
            guidance="Say how many analyser series show a possible drift against the plant reference and that a flag means "
                     "'check calibration', not that an analyser or society is at fault.",
            table=Table(["Analyser", "Metric", "Bias (pp)", "95% CI low", "95% CI high", "Detected"], rows)))
    elif "drift_series_count" in t:
        secs.append(SectionPlan("analyser_drift", "Analyser calibration drift", "fixed",
                                fixed_text="{{fact:drift_series_count}} analyser series were monitored; none showed a confirmed calibration-drift flag."))
    else:
        secs.append(SectionPlan("analyser_drift", "Analyser calibration drift", "fixed",
                                fixed_text="No analyser drift data was supplied for this period."))
    if has_cases or has_alerts or "lab_results_count" in t:
        secs.append(SectionPlan(
            "actions_taken", "Actions taken", "llm",
            guidance="Summarise the workflow status of cases or alerts (open, under review, resample requested, waiting for "
                     "laboratory, confirmed, dismissed) and any laboratory results received."))
        secs.append(SectionPlan(
            "open_items", "Open items", "llm",
            guidance="State how many items remain open and the next steps: complete controlled resamples and laboratory "
                     "checks, record dispositions, check analyser calibration where flagged."))
    return Plan("monthly", lang, "Monthly union quality report - {{fact:period_label}}", view, secs)


# ------------------------------------------------------------------------------------------------ case
def _pick_subject(t: FactTable, subject: str | None) -> tuple[str, str]:
    """Return (prefix, 'case'|'alert')."""
    if subject:
        for p in t.cases:
            if p == subject or t.value(f"{p}_case_id") == subject or (subject and t.value(f"{p}_case_id", "").startswith(subject)):
                return p, "case"
        refs = t.meta.get("alert_refs", {})
        for p in t.alerts:
            if subject in (p, refs.get(p)):
                return p, "alert"
        raise ReportInputError(f"no case or alert matches {subject!r} in the supplied data")
    if t.cases:
        return t.cases[0], "case"
    if t.alerts:
        return t.alerts[0], "alert"
    raise ReportInputError("no case or alert in the supplied data")


def _plan_case(t: FactTable, lang: str, subject: str | None) -> Plan:
    p, kind = _pick_subject(t, subject)
    view = FactTable(cases=[p] if kind == "case" else [], alerts=[p] if kind == "alert" else [], meta=dict(t.meta))
    _union(view, t, p + "_")
    view.links = {p: list(t.links.get(p, []))}
    for lp in t.links.get(p, []):
        _union(view, t, lp + "_")
    for k in ("period_label", "methodology_version", "union_label"):
        if k in t:
            view.facts[k] = t.facts[k]
    secs = [SectionPlan("summary", "Summary", "llm", require_caveat=True,
                        guidance="Two to four sentences for a QA officer: what the case is, where and when, its priority and "
                                 "status, and that it is a screening signal that needs a controlled follow-up.")]
    rows: list[list[str]] = []
    if kind == "case" and f"{p}_fat_pct" in t:
        for label, k, b in (("Fat (%)", "fat_pct", "b_fat"), ("SNF (%)", "snf_pct", "b_snf"), ("CLR", "clr", "b_clr"),
                            ("Quantity (L)", "qty", "b_qty")):
            if f"{p}_{k}" in t:
                z = {"fat_pct": "z_fat", "snf_pct": "z_snf", "clr": "z_clr", "qty": "z_qty"}[k]
                rows.append([label, _ph(f"{p}_{k}"), _ph(f"{p}_{b}") if f"{p}_{b}" in t else "",
                             _ph(f"{p}_{z}") if f"{p}_{z}" in t else ""])
        secs.append(SectionPlan("measurements", "Measurements against the society baseline", "code",
                                table=Table(["Measure", "Observed", "Baseline", "z-score"], rows)))
    if kind == "alert":
        rows = [[lbl, _ph(f"{p}_{k}_vs_usual_pct")] for lbl, k in (("Fat vs usual (%)", "fat"), ("SNF vs usual (%)", "snf"),
                                                                    ("CLR vs usual (%)", "clr"), ("Volume vs usual (%)", "volume"))
                if f"{p}_{k}_vs_usual_pct" in t]
        if rows:
            secs.append(SectionPlan("measurements", "Readings against this farmer's usual", "code",
                                    table=Table(["Measure", "Difference"], rows)))
    secs.append(SectionPlan("follow_up", "Follow-up and status", "llm",
                            guidance="Say what follow-up is recommended (re-test, controlled resample, laboratory sample), the "
                                     "current status, and summarise any laboratory results listed."))
    lps = t.links.get(p, [])
    if lps:
        lrows = []
        for lp in lps:
            lrows.append([_ph(f"{lp}_sample_id"), _ph(f"{lp}_test") if f"{lp}_test" in t else "",
                          _ph(f"{lp}_value") if f"{lp}_value" in t else "", _ph(f"{lp}_outcome") if f"{lp}_outcome" in t else "",
                          _ph(f"{lp}_reported") if f"{lp}_reported" in t else ""])
        secs.append(SectionPlan("lab_results", "Laboratory results", "code",
                                table=Table(["Sample", "Test", "Value", "Outcome", "Reported"], lrows)))
    title_ref = f"{p}_case_id" if kind == "case" else f"{p}_farmer_id"
    title = "Case summary - {{fact:%s}}" % title_ref if kind == "case" else "Alert summary - farmer {{fact:%s}}" % title_ref
    plan = Plan("case", lang, title, view, secs, subject=p)
    plan.sections[0].required_refs = ["fact:" + (f"{p}_case_id" if kind == "case" else f"{p}_date")]
    return plan


# ------------------------------------------------------------------------------------------------ farmer
def _plan_farmer(t: FactTable, lang: str, subject: str | None) -> Plan:
    if not t.alerts:
        raise ReportInputError("a farmer notice needs a farmer-level alert (farmer-screening-run alerts.csv or API alert)")
    p, kind = _pick_subject(t, subject) if subject else (t.alerts[0], "alert")
    if kind != "alert":
        raise ReportInputError("a farmer notice is written from a farmer-level alert, not from a society case")
    view = FactTable(alerts=[p])
    for k in ("farmer_id", "society_id", "date", "action"):
        if f"{p}_{k}" in t:
            view.facts[f"{p}_{k}"] = t.facts[f"{p}_{k}"]
    for k in ("farmer_id", "date"):
        if f"{p}_{k}" not in view:
            raise ReportInputError(f"alert is missing {k}; cannot write a farmer notice")
    titles = {"en": "Milk quality re-test notice", "hi": "दूध गुणवत्ता पुनः परीक्षण सूचना",
              "gu": "દૂધ ગુણવત્તા પુનઃ પરીક્ષણ સૂચના"}
    sec = SectionPlan("notice", titles[lang], "llm", require_caveat=True,
                      guidance="A short, respectful notice (about five sentences) to the farmer. Explain that routine checks "
                               "on the milk delivered on the date showed readings different from the usual pattern, that this "
                               "is only a screening signal and not proof, that a re-test is requested, that milk readings vary "
                               "for ordinary reasons, and who to contact. Address the farmer with {{slot:farmer_name}} and "
                               "give contact details with {{slot:contact}}. No accusation, no blame, no mention of penalties.",
                      required_refs=["slot:contact", f"fact:{p}_date"])
    return Plan("farmer", lang, titles[lang], view, [sec], subject=p, farmer_facing=True, max_chars=FARMER_MAX_CHARS)


# ------------------------------------------------------------------------------------------------ manager
def _plan_manager(t: FactTable, lang: str, subject: str | None) -> Plan:
    if "cases_total_count" not in t and "farmer_alerts_count" not in t:
        raise ReportInputError("a manager update needs review cases or alerts")
    if "period_label" not in t:
        raise ReportInputError("a manager update needs a reporting period")
    view = _global_view(t)
    titles = {"en": "Union quality update", "hi": "संघ गुणवत्ता अपडेट", "gu": "સંઘ ગુણવત્તા અપડેટ"}
    ref = "fact:cases_total_count" if "cases_total_count" in t else "fact:farmer_alerts_count"
    sec = SectionPlan("update", titles[lang], "llm", require_caveat=True,
                      guidance=f"A WhatsApp/SMS-length update (at most {MANAGER_MAX_CHARS} characters once numbers are "
                               "substituted; keep it to two or three short sentences): period, number of cases or alerts and "
                               "how many are at the highest priority or still open, and that these are screening signals, not proof.",
                      required_refs=["fact:period_label", ref])
    return Plan("manager", lang, titles[lang], view, [sec], max_chars=MANAGER_MAX_CHARS)


_PLANNERS = {"monthly": _plan_monthly, "case": _plan_case, "farmer": _plan_farmer, "manager": _plan_manager}
