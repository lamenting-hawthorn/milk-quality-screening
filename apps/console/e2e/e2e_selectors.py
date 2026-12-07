"""All selectors for the live end-to-end run, in one place.

Each entry has a `data-testid` value (the contract with the screen code) and an optional fallback that uses
roles, labels or attributes that exist today. The test prefers the test id. When only the fallback matches, the
run records it and prints a list at the end: those are the test ids that the screens still have to add.

To rename a test id, change its string below. Nothing else in the tests names a test id.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from playwright.sync_api import Locator, Page


@dataclass(frozen=True)
class Sel:
    testid: str
    fallback: Callable[[Page], Locator] | None = None
    note: str = ""


def _btn(name: str | re.Pattern[str], exact: bool = False) -> Callable[[Page], Locator]:
    return lambda p: p.get_by_role("button", name=name, exact=exact)


def _link(name: str | re.Pattern[str]) -> Callable[[Page], Locator]:
    return lambda p: p.get_by_role("link", name=name)


def _kpi(label: str) -> Callable[[Page], Locator]:
    # The number sits in the same card as its label.
    return lambda p: p.get_by_text(label, exact=True).locator("xpath=..")


IGNORE_CASE = re.IGNORECASE

SEL: dict[str, Sel] = {
    # sign-in and sign-out
    "sign_in_key": Sel("sign-in-key", lambda p: p.get_by_label("API key", exact=True)),
    "sign_in_base": Sel("sign-in-base", lambda p: p.get_by_label("API address")),
    "sign_in_submit": Sel("sign-in-submit", _btn("Sign in", exact=True)),
    "sign_in_error": Sel("sign-in-error", lambda p: p.get_by_role("alert")),
    "open_demo": Sel("open-demo"),
    "sign_out": Sel("sign-out", _btn("Sign out", exact=True)),
    "demo_banner": Sel("demo-banner"),
    # navigation (the test opens a screen with its nav link)
    "nav_overview": Sel("nav-overview", _link("Overview")),
    "nav_cases": Sel("nav-cases", _link(re.compile(r"^Cases", IGNORE_CASE))),
    "nav_runs": Sel("nav-runs", _link(re.compile(r"screening runs", IGNORE_CASE)), "screen not in the console yet"),
    "nav_lab": Sel("nav-lab", _link(re.compile(r"^Lab", IGNORE_CASE))),
    "nav_reports": Sel("nav-reports", _link("Reports")),
    "nav_devices": Sel("nav-devices", _link(re.compile(r"^Devices", IGNORE_CASE))),
    # overview numbers; each element holds the number as its text
    "overview_total": Sel("overview-total-cases", _kpi("Cases in period")),
    "overview_active": Sel("overview-active-cases", None, "no fallback: the card shows it as a sub label"),
    "overview_attention": Sel("overview-needs-attention", _kpi("Needs attention")),
    "overview_escalations": Sel("overview-escalations", _kpi("Escalated to a person")),
    # cases; the row keeps data-case="<alert id>"
    "case_row": Sel("case-row", lambda p: p.locator("[data-case]")),
    "case_status": Sel("case-status", None, "text of the status chip on the case detail"),
    "case_acknowledge": Sel("case-action-acknowledge",
                            lambda p: p.get_by_role("group", name="Case actions").get_by_role("button", name="Acknowledge", exact=True)),
    "case_retest": Sel("case-action-request-retest",
                       lambda p: p.get_by_role("group", name="Case actions").get_by_role("button", name="Request re-test", exact=True)),
    "case_resolve": Sel("case-action-resolve",
                        lambda p: p.get_by_role("group", name="Case actions").get_by_role("button", name="Resolve", exact=True)),
    "case_summary": Sel("case-summary", _btn("Case summary")),
    "confirm_dialog": Sel("confirm-dialog", lambda p: p.get_by_role("dialog")),
    "confirm_action": Sel("confirm-action"),
    "resolution_select": Sel("resolution-select", lambda p: p.locator("select#resolution")),
    # screening runs
    "run_upload_input": Sel("run-upload-input", lambda p: p.locator("input[type=file]")),
    "run_upload_submit": Sel("run-upload-submit", _btn(re.compile(r"^(upload|start|screen)", IGNORE_CASE))),
    "run_status": Sel("run-status", None, "text of the run state: queued, running, done or failed"),
    "run_results": Sel("run-results", None, "container of the finished run"),
    "run_review_row": Sel("run-review-row", None, "one row for each review case of the run"),
    # lab
    "lab_scan_button": Sel("lab-scan-button", _btn(re.compile(r"scan", IGNORE_CASE))),
    "lab_scan_input": Sel("lab-scan-input", lambda p: p.locator("input[type=file]")),
    "lab_extraction": Sel("lab-extraction", None, "container of the proposed fields"),
    "field_confirm": Sel("field-confirm", _btn(re.compile(r"^confirm", IGNORE_CASE)), "one button for each flagged field"),
    "lab_save": Sel("lab-save", _btn(re.compile(r"^(save|record)", IGNORE_CASE))),
    # devices
    "device_verify": Sel("device-verify", _btn("Verify", exact=True), "one button for each device"),
    # Only a check that ran now has this id. The chip that shows the state at the last sync does not, so a test cannot pass on it.
    "chain_result": Sel("chain-result", None, "text of the verdict of the first checked device, and data-ok=true|false"),
    # reports
    "report_provider": Sel("report-provider", None, "optional: only if the screen shows a provider choice"),
    "report_generate": Sel("report-generate", _btn("Generate report", exact=True)),
    "report_output": Sel("report-output", _btn("Download .md"), "rendered report text; the fallback only shows that a report exists"),
}
