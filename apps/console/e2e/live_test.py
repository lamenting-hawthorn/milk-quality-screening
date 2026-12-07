"""Live end-to-end steps for the console: real API, real console build, Python Playwright.

Run it through run.sh. The script reads these variables:
  E2E_API_URL, E2E_WEB_URL, E2E_KEYS_FILE, E2E_FIXTURES, E2E_ARTIFACTS

Rules for the test:
  - Each step starts from a known place and sets up its own sign-in, so a failed step does not hide the next one.
  - Waits are for a visible state or for an API value. There are no fixed sleeps.
  - API keys are read from a file and never printed.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright
from playwright.sync_api import TimeoutError as PWTimeout

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e2e_selectors import SEL  # noqa: E402

API = os.environ["E2E_API_URL"].rstrip("/")
WEB = os.environ["E2E_WEB_URL"].rstrip("/")
KEYS: dict[str, str] = json.loads(Path(os.environ["E2E_KEYS_FILE"]).read_text())
FIX: dict[str, Any] = json.loads(Path(os.environ["E2E_FIXTURES"]).read_text())
ART = Path(os.environ.get("E2E_ARTIFACTS", "artifacts"))
ART.mkdir(parents=True, exist_ok=True)

SHORT = 8_000       # ms: a screen change
LONG = 30_000       # ms: a server round trip that may be slow
RUN_TIMEOUT_S = 150  # the screening engine

FALLBACKS: dict[str, str] = {}   # selector name -> note, for names where only the fallback matched
CONSOLE_PROBLEMS: list[str] = []
RESULTS: list[dict[str, Any]] = []


class StepSkip(Exception):
    pass


# ------------------------------------------------------------------ API helpers (the test's own view of the truth)
def api(key: str, path: str, method: str = "GET", body: dict | None = None) -> tuple[int, Any]:
    data = json.dumps(body).encode() if body is not None else None
    headers = {"X-API-Key": KEYS[key]}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(API + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw.decode(errors="replace")


def api_ok(key: str, path: str) -> Any:
    status, body = api(key, path)
    assert status == 200, f"GET {path} as {key} answered {status}: {str(body)[:200]}"
    return body


def poll(fn: Callable[[], Any], timeout: float, what: str, every: float = 0.25) -> Any:
    """Return the first truthy value of fn(). Fail with `what` after `timeout` seconds."""
    end = time.monotonic() + timeout
    last: Any = None
    while time.monotonic() < end:
        last = fn()
        if last:
            return last
        time.sleep(every)
    raise AssertionError(f"timeout after {timeout:.0f} s: {what} (last value: {str(last)[:200]})")


# ------------------------------------------------------------------ selector helpers
def loc(page: Page, name: str):
    s = SEL[name]
    tid = page.locator(f'[data-testid="{s.testid}"]')
    if s.fallback is None:
        return tid.first
    return tid.or_(s.fallback(page)).first


def note_fallback(page: Page, name: str) -> None:
    s = SEL[name]
    if page.locator(f'[data-testid="{s.testid}"]').count() == 0:
        FALLBACKS[name] = s.testid


def wait(page: Page, name: str, state: str = "visible", timeout: int = SHORT):
    el = loc(page, name)
    el.wait_for(state=state, timeout=timeout)
    if state == "visible":
        note_fallback(page, name)
    return el


def click(page: Page, name: str, timeout: int = SHORT) -> None:
    el = wait(page, name, timeout=timeout)
    el.click(timeout=timeout)


def has(page: Page, name: str, timeout: int = 1500) -> bool:
    try:
        loc(page, name).wait_for(state="visible", timeout=timeout)
        note_fallback(page, name)
        return True
    except PWTimeout:
        return False


def shot(page: Page, name: str, tag: str) -> None:
    page.screenshot(path=str(ART / f"{name}-{tag}.png"), full_page=False)


# ------------------------------------------------------------------ session helpers
def sign_in(page: Page, key_name: str) -> None:
    page.goto(f"{WEB}/sign-in")
    wait(page, "sign_in_key").fill(KEYS[key_name])
    base = loc(page, "sign_in_base")
    if base.count() and base.input_value().rstrip("/") != API:
        base.fill(API)
    click(page, "sign_in_submit")
    page.wait_for_url(lambda u: "/sign-in" not in u, timeout=LONG)
    page.locator("main").first.wait_for(state="visible", timeout=LONG)
    assert page.locator('[data-testid="demo-banner"]').count() == 0, "the console opened in sample-data mode"


def sign_out(page: Page) -> None:
    click(page, "sign_out")
    page.wait_for_url(re.compile(r"/sign-in"), timeout=SHORT)


class Session:
    """Remember who is signed in, so a step signs out and in only when it must."""
    who: str | None = None

    @classmethod
    def as_(cls, page: Page, key_name: str) -> None:
        if cls.who == key_name:
            return
        if cls.who is not None:
            sign_out(page)
        sign_in(page, key_name)
        cls.who = key_name


def open_nav(page: Page, name: str) -> None:
    click(page, name)
    page.locator("main").first.wait_for(state="visible", timeout=SHORT)


def first_int(text: str) -> int | None:
    m = re.search(r"\d[\d,]*", text or "")
    return int(m.group(0).replace(",", "")) if m else None


# ------------------------------------------------------------------ steps
STATE: dict[str, Any] = {}


def step_1_sign_in(page: Page) -> None:
    Session.who = None
    sign_in(page, "union_qa")
    Session.who = "union_qa"
    me = api_ok("union_qa", "/v1/me")
    assert me["role"] == "union_qa", me
    assert page.evaluate("sessionStorage.getItem('console.session.key')") is not None
    assert page.evaluate("localStorage.length") == 0 or "console.session.key" not in "".join(
        page.evaluate("Object.keys(localStorage)")), "the key must not be in localStorage"
    shot(page, "01-overview", STATE["tag"])


def compare_overview(page: Page, key_name: str) -> list[str]:
    expected = api_ok(key_name, "/v1/overview")
    pairs = [("overview_total", "total_cases"), ("overview_attention", "needs_attention_count"),
             ("overview_escalations", "escalations")]
    if page.locator(f'[data-testid="{SEL["overview_active"].testid}"]').count():
        pairs.append(("overview_active", "active_cases"))
    seen: dict[str, int | None] = {}

    def match() -> bool:
        for sel_name, field in pairs:
            seen[field] = first_int(loc(page, sel_name).inner_text())
        return all(seen[f] == expected[f] for _, f in pairs)

    try:
        poll(match, 12, "overview numbers equal GET /v1/overview")
    except AssertionError:
        raise AssertionError(f"overview differs: screen {seen}, API {{{', '.join(f'{f}: {expected[f]}' for _, f in pairs)}}}")
    for sel_name, _ in pairs:
        note_fallback(page, sel_name)
    return [f for _, f in pairs]


def step_2_overview(page: Page) -> None:
    Session.as_(page, "union_qa")
    open_nav(page, "nav_overview")
    wait(page, "overview_total", timeout=LONG)
    fields = compare_overview(page, "union_qa")
    STATE["overview_fields"] = fields


def step_3_case_actions(page: Page) -> None:
    Session.as_(page, "union_qa")
    alerts = api_ok("union_qa", "/v1/alerts?status=open")
    assert alerts, "the seed has no open case"
    case_id = alerts[0]["id"]
    STATE["case_id"] = case_id
    open_nav(page, "nav_cases")
    wait(page, "case_row", timeout=LONG)
    row = page.locator(f'[data-case="{case_id}"]')
    if row.count():
        row.first.click()
    page.goto(f"{WEB}/cases/{case_id}")
    page.locator("main").first.wait_for(state="visible", timeout=SHORT)
    wait(page, "case_acknowledge", timeout=LONG)
    shot(page, "03-case", STATE["tag"])

    def status() -> str:
        return api_ok("union_qa", f"/v1/alerts/{case_id}")["status"]

    def do(action_sel: str, expect: str, resolution: str | None = None) -> None:
        click(page, action_sel)
        wait(page, "confirm_dialog")
        if resolution:
            pick(page, "resolution_select", resolution)
        click(page, "confirm_action")
        loc(page, "confirm_dialog").wait_for(state="hidden", timeout=LONG)
        poll(lambda: status() == expect, 15, f"API status is {expect}")

    do("case_acknowledge", "acknowledged")
    do("case_retest", "retest_pending")
    do("case_resolve", "resolved", resolution="cleared_on_retest")
    final = api_ok("union_qa", f"/v1/alerts/{case_id}")
    assert final["resolution"] == "cleared_on_retest", final["resolution"]
    actions = [e["action"] for e in final["events"]]
    assert actions == ["acknowledge", "request_retest", "resolve"], actions
    assert all(e["actor_role"] == "union_qa" for e in final["events"]), final["events"]


def step_4_screening_run(page: Page) -> None:
    Session.as_(page, "union_qa")
    if not has(page, "nav_runs", 3000):
        raise AssertionError("no navigation link for Screening runs (the screen is not in the console yet)")
    open_nav(page, "nav_runs")
    workbook = Path(FIX["workbook"])
    before = {r["id"] for r in api_ok("union_qa", "/v1/screening-runs")["runs"]}
    loc(page, "run_upload_input").set_input_files(str(workbook))
    note_fallback(page, "run_upload_input")
    if has(page, "run_upload_submit", 2000):
        loc(page, "run_upload_submit").click()
    run = poll(lambda: next((r for r in api_ok("union_qa", "/v1/screening-runs")["runs"] if r["id"] not in before), None),
               20, "the API has a new screening run after the upload")
    done = poll(lambda: (lambda r: r if r["status"] in ("done", "failed") else None)(
        api_ok("union_qa", f"/v1/screening-runs/{run['id']}")), RUN_TIMEOUT_S, "the run ends")
    assert done["status"] == "done", f"run failed: {done.get('error')}"
    STATE["run"] = done
    status_el = wait(page, "run_status", timeout=LONG)
    poll(lambda: re.search(r"done|complete|finished", status_el.inner_text(), re.I), 20, "the screen shows the run as done")
    expected = done["review_case_count"] or 0
    assert done["mode"] == "detection" and expected > 0, f"fixture problem: mode {done['mode']}, {expected} review cases"
    wait(page, "run_review_row", timeout=LONG)
    n = page.locator(f'[data-testid="{SEL["run_review_row"].testid}"]').count()
    assert n == expected, f"the API has {expected} review cases, the screen shows {n}"
    shot(page, "04-runs", STATE["tag"])


def pick(page: Page, key: str, value: str) -> None:
    """Choose an option in a BoardUI select. A zero-delay click does not open the trigger."""
    trigger = loc(page, key)
    trigger.click(delay=80)
    testid = SEL[key].testid
    option = page.get_by_test_id(f"{testid}-option-{value}")
    if option.count():
        option.first.click()
    else:
        page.get_by_role("option", name=re.compile(value.replace("_", "[ _-]"), re.I)).first.click()
    note_fallback(page, key)


def step_5_lab_scan(page: Page) -> None:
    Session.as_(page, "lab")
    sid = FIX["sample_id"]
    open_nav(page, "nav_lab")
    printout = FIX["printout"]
    if not has(page, "lab_scan_button", 3000) and page.locator(SEL["lab_scan_input"].fallback and "input[type=file]").count() == 0:
        raise AssertionError("the Lab screen has no scan control (no scan button, no file input)")
    try:
        with page.expect_file_chooser(timeout=4000) as fc:
            click(page, "lab_scan_button")
        fc.value.set_files(printout)
    except PWTimeout:
        loc(page, "lab_scan_input").set_input_files(printout)
        note_fallback(page, "lab_scan_input")
    # The proposed fields are shown: the container, or the sample id of the printout in a field.
    page.wait_for_function(
        """([id, tid]) => !!document.querySelector(`[data-testid="${tid}"]`) ||
            document.body.innerText.includes(id) || [...document.querySelectorAll('input,textarea')].some(i => i.value.includes(id))""",
        arg=[sid, SEL["lab_extraction"].testid], timeout=60_000)
    note_fallback(page, "lab_extraction")
    confirmed = 0
    while confirmed < 40 and has(page, "field_confirm", 800):
        loc(page, "field_confirm").click()
        confirmed += 1
    STATE["fields_confirmed"] = confirmed
    shot(page, "05-lab-scan", STATE["tag"])
    # The printout gives no outcome, so the person chooses one for each row.
    for i in range(page.get_by_test_id("lab-outcome").count()):
        page.get_by_test_id("lab-outcome").nth(i).click(delay=80)
        page.get_by_test_id("lab-outcome-option-within_limits").first.click()
    click(page, "lab_save")
    saved = poll(lambda: api("lab", f"/v1/lab-results?sample_id={sid}")[1] or None, 20,
                 f"the API has a lab result for sample {sid}")
    assert all(r["sample_id"] == sid for r in saved), saved
    truth = {re.sub(r"[^a-z0-9]", "", r["test"].lower()): r["result"] for r in FIX["printout_truth"]["rows"]}
    problems = []
    for r in saved:
        key = re.sub(r"[^a-z0-9]", "", (r["test"] or "").lower())
        want = next((v for k, v in truth.items() if k and (k in key or key in k)), None)
        if want is None:
            problems.append(f"test {r['test']!r} is not on the printout")
        elif isinstance(want, float) and (r["value"] is None or abs(r["value"] - want) > 0.05):
            problems.append(f"{r['test']}: saved {r['value']}, printout {want}")
    assert not problems, "; ".join(problems)
    STATE["lab_saved"] = len(saved)


def step_6_verify_chain(page: Page) -> None:
    Session.as_(page, "union_qa")
    open_nav(page, "nav_devices")
    devices = api_ok("union_qa", "/v1/devices")
    dev = (devices["devices"] if isinstance(devices, dict) else devices)[0]
    api_chain = api_ok("union_qa", f"/v1/collections/verify-chain?device_id={dev['id']}")
    assert api_chain["ok"] is True, api_chain
    click(page, "device_verify", timeout=LONG)
    verdict = wait(page, "chain_result", timeout=LONG)
    text = verdict.inner_text()
    assert re.search(r"intact|ok|valid", text, re.I) and not re.search(r"fail", text, re.I), f"screen verdict: {text!r}"
    shot(page, "06-devices", STATE["tag"])


def step_7_report(page: Page) -> None:
    Session.as_(page, "union_qa")
    case_id = STATE.get("case_id") or api_ok("union_qa", "/v1/alerts")[0]["id"]
    page.goto(f"{WEB}/cases/{case_id}")
    page.locator("main").first.wait_for(state="visible", timeout=SHORT)
    click(page, "case_summary", timeout=LONG)
    page.wait_for_url(re.compile(r"/reports"), timeout=SHORT)
    if has(page, "report_provider", 1000):
        pick(page, "report_provider", "template")
    click(page, "report_generate")
    wait(page, "report_output", timeout=LONG)
    audit = poll(lambda: [a for a in api_ok("union_qa", "/v1/audit?entity_type=report")
                          if a["action"] == "report.generate" and a["entity_id"] == case_id] or None,
                 15, "the audit log has a report.generate entry for the case")
    assert audit[0]["detail"]["provider"] == "template", audit[0]["detail"]
    assert audit[0]["detail"]["data_leaves_host"] is False, audit[0]["detail"]
    shot(page, "07-report", STATE["tag"])


def step_8_tenant_isolation(page: Page) -> None:
    Session.as_(page, "union_qa")
    a_ids = {a["id"] for a in api_ok("union_qa", "/v1/alerts")}
    assert a_ids, "the first union has no cases"
    sign_out(page)
    Session.who = None
    assert page.evaluate("sessionStorage.getItem('console.session.key')") is None, "sign-out left the key in the tab"
    # A page of the first union must not open without a key.
    page.goto(f"{WEB}/cases")
    page.wait_for_url(re.compile(r"/sign-in"), timeout=SHORT)
    sign_in(page, "union_qa_b")
    Session.who = "union_qa_b"
    b_ids = {a["id"] for a in api_ok("union_qa_b", "/v1/alerts")}
    assert b_ids and not (a_ids & b_ids), "the seed must give the second union its own cases"
    assert api("union_qa_b", f"/v1/alerts/{next(iter(a_ids))}")[0] == 404, "the API answered a cross-union id"
    open_nav(page, "nav_cases")
    wait(page, "case_row", timeout=LONG)
    page.wait_for_load_state("networkidle")
    shown = set(page.eval_on_selector_all("[data-case]", "els => els.map(e => e.getAttribute('data-case'))"))
    assert shown, "the second union sees no rows"
    assert shown <= b_ids, f"{len(shown - b_ids)} rows are not from the second union"
    assert not (shown & a_ids), "rows of the first union are on the screen"
    html = page.content()
    short = lambda i: "C-" + i.replace("-", "")[:5].upper()  # noqa: E731
    b_short = {short(i) for i in b_ids}
    leaked = [i for i in a_ids if i in html or (short(i) not in b_short and short(i) in page.inner_text("body"))]
    assert not leaked, f"{len(leaked)} ids of the first union are in the page"
    open_nav(page, "nav_overview")
    wait(page, "overview_total", timeout=LONG)
    compare_overview(page, "union_qa_b")
    shot(page, "08-other-union", STATE["tag"])


def step_9_screenshots(browser: Browser) -> None:
    """The main screens at 1440 dark, 1440 light and 390. These are evidence, not checks of layout."""
    configs = [("1440-dark", 1440, 900, "dark"), ("1440-light", 1440, 900, "light"), ("390-dark", 390, 844, "dark")]
    routes = [("overview", "/"), ("cases", "/cases"), ("societies", "/societies"), ("lab", "/lab"),
              ("reports", "/reports"), ("devices", "/devices")]
    for tag, w, h, theme in configs:
        ctx = new_context(browser, w, h, theme)
        try:
            page = ctx.new_page()
            sign_in(page, "union_qa")
            for name, path in routes:
                page.goto(WEB + path)
                page.locator("main").first.wait_for(state="visible", timeout=SHORT)
                page.wait_for_load_state("networkidle")
                shot(page, f"screen-{name}", tag)
        finally:
            ctx.close()


# ------------------------------------------------------------------ runner
def new_context(browser: Browser, w: int, h: int, theme: str) -> BrowserContext:
    ctx = browser.new_context(viewport={"width": w, "height": h}, color_scheme=theme, has_touch=w < 1024,
                              accept_downloads=True)
    ctx.add_init_script(f"localStorage.setItem('console.theme', '{theme}')")
    return ctx


def run_step(label: str, fn: Callable[..., None], *args: Any) -> None:
    t0 = time.monotonic()
    rec: dict[str, Any] = {"step": label, "status": "pass", "reason": ""}
    try:
        fn(*args)
    except StepSkip as e:
        rec.update(status="skip", reason=str(e))
    except Exception as e:  # noqa: BLE001 - the report shows every failure
        rec.update(status="FAIL", reason=f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}"[:300])
        traceback.print_exc(limit=3)
        for a in args:
            if isinstance(a, Page):
                try:
                    a.screenshot(path=str(ART / f"fail-{label.split('.')[0]}-{STATE['tag']}.png"))
                except Exception:  # noqa: BLE001
                    pass
    rec["seconds"] = round(time.monotonic() - t0, 1)
    RESULTS.append(rec)
    print(f"  [{rec['status']:>4}] {label} ({rec['seconds']} s) {rec['reason']}", flush=True)


def main() -> int:
    t0 = time.monotonic()
    STATE["tag"] = "1440-dark"
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = new_context(browser, 1440, 900, "dark")
        page = ctx.new_page()
        page.set_default_timeout(LONG)
        page.on("console", lambda m: CONSOLE_PROBLEMS.append(f"{m.type}: {m.text[:160]}") if m.type == "error" else None)
        page.on("pageerror", lambda e: CONSOLE_PROBLEMS.append(f"pageerror: {str(e)[:160]}"))
        page.on("response", lambda r: CONSOLE_PROBLEMS.append(f"http {r.status} {r.request.method} {r.url.split('?')[0].replace(API, '')}")
                if r.status >= 400 and r.url.startswith(API) else None)
        try:
            run_step("1. Sign in with the union QA key", step_1_sign_in, page)
            run_step("2. Overview equals GET /v1/overview", step_2_overview, page)
            run_step("3. Case: acknowledge, re-test, resolve", step_3_case_actions, page)
            run_step("4. Upload a workbook to Screening runs", step_4_screening_run, page)
            run_step("5. Lab: scan, confirm fields, save", step_5_lab_scan, page)
            run_step("6. Verify a device chain", step_6_verify_chain, page)
            run_step("7. Generate a case report (template)", step_7_report, page)
            run_step("8. Other union sees none of the first union's rows", step_8_tenant_isolation, page)
        finally:
            ctx.close()
        run_step("9. Screenshots: 1440 dark, 1440 light, 390", step_9_screenshots, browser)
        browser.close()

    total = round(time.monotonic() - t0, 1)
    print("\nStep results")
    for r in RESULTS:
        print(f"  {r['status']:>4}  {r['step']}  {r['reason']}")
    if FALLBACKS:
        print("\nSelectors that matched only through the fallback (add these test ids):")
        for name, tid in sorted(FALLBACKS.items()):
            print(f"  {name}: data-testid=\"{tid}\"")
    if CONSOLE_PROBLEMS:
        print(f"\nBrowser console errors in the live run ({len(CONSOLE_PROBLEMS)}), first 10:")
        for line in CONSOLE_PROBLEMS[:10]:
            print("  " + line)
    (ART / "results.json").write_text(json.dumps({"seconds": total, "steps": RESULTS, "fallbacks": FALLBACKS,
                                                  "console_errors": CONSOLE_PROBLEMS}, indent=1))
    print(f"\nTest time {total} s")
    return 1 if any(r["status"] == "FAIL" for r in RESULTS) else 0


if __name__ == "__main__":
    raise SystemExit(main())
