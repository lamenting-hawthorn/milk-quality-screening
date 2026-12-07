"""Smoke test for the demo-mode console. Run it through smoke.sh (it builds with VITE_DEMO_MODE=1 and serves it).

For every route, at 390 and 1440 wide, the test fails on:
  - a browser console error or an uncaught page error
  - horizontal overflow (scrollWidth larger than clientWidth) on the page or on the body
  - a missing main landmark

Routes: the fixed list below, plus every internal link in the main navigation, plus the first case. A screen
that is added to the navigation is covered without a change here.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

WEB = os.environ["E2E_WEB_URL"].rstrip("/")
ART = Path(os.environ.get("E2E_ARTIFACTS", "artifacts"))
ART.mkdir(parents=True, exist_ok=True)

FIXED = ["/", "/cases", "/societies", "/lab", "/reports", "/experiments", "/devices", "/settings", "/no-such-page"]
VIEWPORTS = [(1440, 900), (390, 844)]  # 1440 first: it shows the nav links that 390 reuses
SETTLE_MS = 700  # the screens animate counts and charts; this is the one allowed fixed wait


def discover(page: Page) -> list[str]:
    hrefs = page.eval_on_selector_all(
        "nav a[href^='/'], aside a[href^='/']", "els => els.map(e => e.getAttribute('href'))")
    paths = []
    for h in hrefs:
        p = h.split("?")[0].split("#")[0]
        if p not in paths:
            paths.append(p)
    return paths


def main() -> int:
    problems: list[str] = []
    routes_seen: set[str] = set()
    found: list[str] = []
    t0 = time.monotonic()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for w, h in VIEWPORTS:
            ctx = browser.new_context(viewport={"width": w, "height": h}, color_scheme="dark", has_touch=w < 1024)
            ctx.add_init_script("localStorage.setItem('console.theme', 'dark')")
            page = ctx.new_page()
            current = {"route": "(start)"}

            def on_console(m, w=w):
                if m.type == "error":
                    problems.append(f"{w}px {current['route']}: console error: {m.text[:200]}")

            page.on("console", on_console)
            page.on("pageerror", lambda e, w=w: problems.append(f"{w}px {current['route']}: page error: {str(e)[:200]}"))

            def check(route: str) -> None:
                current["route"] = route
                page.goto(WEB + route)
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(SETTLE_MS)
                routes_seen.add(route)
                if page.locator("main, [role=main]").count() == 0:
                    problems.append(f"{w}px {route}: no main landmark")
                over = page.evaluate(
                    "() => [document.documentElement, document.body].map(e => [e.scrollWidth, e.clientWidth])")
                if any(sw > cw for sw, cw in over):
                    problems.append(f"{w}px {route}: horizontal overflow (scrollWidth {over[0][0]} > clientWidth {over[0][1]})")

            check("/sign-in")
            page.click("[data-testid=open-demo]")
            page.wait_for_selector("[data-testid=demo-banner]")
            routes = list(FIXED)
            if w >= 1024:
                found.extend(discover(page))
            for p in found:
                if p not in routes:
                    routes.append(p)
            page.goto(WEB + "/cases?attn=1&group=priority")
            page.wait_for_selector("[data-case]")
            first = page.get_attribute("[data-case]", "data-case")
            routes.append(f"/cases/{first}")
            for r in routes:
                check(r)
            ctx.close()
        browser.close()
    print(f"Visited {len(routes_seen)} routes at {len(VIEWPORTS)} widths in {time.monotonic() - t0:.1f} s")
    print("Routes: " + ", ".join(sorted(routes_seen)))
    (ART / "smoke.json").write_text(json.dumps({"routes": sorted(routes_seen), "problems": problems}, indent=1))
    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print("  - " + p)
        return 1
    print("No problems.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
