"""Take screenshots of every screen in sample-data mode (dark and light).

Usage: start the app (npm run preview -- --port 4173), then run
  python3 scripts/screenshots.py [base_url] [out_dir]
Needs the Python package "playwright" and a Chromium build.
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:4173"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "docs/screenshots")
OUT.mkdir(parents=True, exist_ok=True)

SCREENS = [
    ("overview", "/"),
    ("cases", "/cases"),
    ("cases-peek", "/cases?peek=FIRST"),
    ("case-detail", "/cases/FIRST"),
    ("societies", "/societies"),
    ("routes", "/societies?tab=routes"),
    ("lab", "/lab"),
    ("reports", "/reports"),
    ("experiments", "/experiments"),
    ("devices", "/devices"),
    ("settings", "/settings"),
]


def run(headless=True):
    problems = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
        for theme in ("dark", "light"):
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme=theme)
            ctx.add_init_script(f"localStorage.setItem('console.theme', '{theme}')")
            page = ctx.new_page()
            page.on("console", lambda m: problems.append(f"[{theme}] {m.type}: {m.text}") if m.type in ("error", "warning") else None)
            page.on("pageerror", lambda e: problems.append(f"[{theme}] pageerror: {e}"))
            page.goto(BASE + "/sign-in")
            page.wait_for_selector("[data-testid=open-demo]")
            page.screenshot(path=str(OUT / f"{theme}-sign-in.png"))
            page.click("[data-testid=open-demo]")
            page.wait_for_selector("[data-testid=demo-banner]")
            page.wait_for_timeout(600)
            first = None
            for name, path in SCREENS:
                if "FIRST" in path:
                    if first is None:
                        page.goto(BASE + "/cases?attn=1&group=priority")
                        page.wait_for_selector("[data-case]")
                        first = page.get_attribute("[data-case]", "data-case")
                    path = path.replace("FIRST", first)
                if path.startswith("/societies?tab"):
                    page.goto(BASE + "/societies")
                    page.wait_for_selector("table")
                    page.get_by_text("Routes", exact=True).click()
                else:
                    page.goto(BASE + path)
                page.wait_for_load_state("networkidle")
                if name == "experiments":
                    page.wait_for_timeout(800)
                    page.screenshot(path=str(OUT / f"{theme}-experiments-empty.png"))
                    page.get_by_role("button", name="Load sample outputs").click()
                if name == "reports":
                    page.get_by_role("button", name="Generate report").click()
                page.wait_for_timeout(1200)
                page.screenshot(path=str(OUT / f"{theme}-{name}.png"))
            ctx.close()
        # Four widths for the main screens, and the inbox at 820x1180.
        sizes = {1440: 900, 1024: 768, 820: 1180, 390: 844}
        for width, height in sizes.items():
            ctx = browser.new_context(viewport={"width": width, "height": height}, color_scheme="dark", has_touch=width < 1024)
            ctx.add_init_script("localStorage.setItem('console.theme', 'dark')")
            page = ctx.new_page()
            page.on("pageerror", lambda e, w=width: problems.append(f"[{w}] pageerror: {e}"))
            page.goto(BASE + "/sign-in")
            page.click("[data-testid=open-demo]")
            page.wait_for_selector("[data-testid=demo-banner]")
            page.goto(BASE + "/")
            page.wait_for_timeout(1000)
            page.screenshot(path=str(OUT / f"responsive-{width}-overview.png"))
            page.goto(BASE + "/cases?attn=1&group=priority")
            page.wait_for_selector("[data-case]")
            page.wait_for_timeout(800)
            page.screenshot(path=str(OUT / f"responsive-{width}-cases.png"))
            case_id = page.get_attribute("[data-case]", "data-case")
            page.goto(BASE + f"/cases?attn=1&group=priority&peek={case_id}")
            page.wait_for_selector("[aria-label='Case details']")
            page.wait_for_timeout(800)
            page.screenshot(path=str(OUT / f"responsive-{width}-cases-peek.png"))
            page.goto(BASE + f"/cases/{case_id}")
            page.wait_for_timeout(1200)
            page.screenshot(path=str(OUT / f"responsive-{width}-case-detail.png"))
            ctx.close()
        ctx = browser.new_context(viewport={"width": 820, "height": 1180}, color_scheme="dark")
        page = ctx.new_page()
        page.goto(BASE + "/sign-in")
        page.click("[data-testid=open-demo]")
        page.wait_for_selector("[data-testid=demo-banner]")
        page.goto(BASE + "/cases?attn=1&group=priority")
        page.wait_for_selector("[data-case]")
        page.wait_for_timeout(800)
        page.screenshot(path=str(OUT / "dark-cases-820x1180.png"))
        ctx.close()
        browser.close()
    return problems


if __name__ == "__main__":
    issues = run()
    print("\n".join(sorted(set(issues))) or "no console problems")
