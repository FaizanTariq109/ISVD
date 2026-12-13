"""Replay original synthetic defensive cases through the live local hybrid UI."""

import argparse
import json
import os
from pathlib import Path
from time import monotonic

import httpx
from playwright.sync_api import expect, sync_playwright

from training.data import ROOT, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--output", type=Path, default=ROOT / "reports/screenshots/hybrid-live")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    url = f"http://127.0.0.1:{args.port}"
    observed = []
    with httpx.Client(base_url=url, timeout=6, trust_env=False) as api, sync_playwright() as playwright:
        health = api.get("/api/health").raise_for_status().json()
        if health["detection_mode"] != "hybrid" or not health["model_ready"]:
            raise RuntimeError("The live hybrid service with the GGNN is required.")
        channel = os.getenv("ISVD_BROWSER_CHANNEL", "msedge" if os.name == "nt" else "")
        browser = playwright.chromium.launch(headless=True, **({"channel": channel} if channel else {}))
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.context.grant_permissions(["clipboard-read", "clipboard-write"])
        page.goto(url)
        editor = page.get_by_role("textbox", name="C source code")
        action = page.get_by_role("button", name="Analyze code")
        for invalid in ("def add(a, b):\n    return a + b", "int one(void) {return 1;} int two(void) {return 2;}"):
            editor.fill(invalid)
            action.click()
            expect(page.get_by_role("alert")).to_be_visible()
        cases = (("review", "int per_group(int count) {\n    return 120 / count;\n}", True),
                 ("guarded", "int per_group(int count) {\n    return count == 0 ? 0 : 120 / count;\n}", False))
        for label, source, review in cases:
            editor.fill(source)
            started = monotonic()
            action.click()
            expect(page.get_by_role("heading", name="Vulnerability analysis results")).to_be_visible(timeout=100_000)
            elapsed = round(monotonic() - started, 3)
            key = page.url.rsplit("/", 1)[-1]
            result = api.get("/api/history/" + key).raise_for_status().json()
            static_items = result["detection"]["findings"]
            if bool(static_items) != review:
                raise RuntimeError("The live pair had unexpected static evidence.")
            if review:
                expect(page.get_by_text("CWE-369", exact=False)).to_be_visible()
                page.get_by_role("button", name="Line 2").click()
                expect(page.get_by_label("Analyzed C source")).to_be_focused()
            pending = page.locator("#guidance-progress").is_visible()
            if pending:
                page.screenshot(path=args.output / (label + "-pending.png"), full_page=True, animations="disabled")
            expect(page.locator("#guidance-progress")).to_be_hidden(timeout=110_000)
            result = api.get("/api/history/" + key).raise_for_status().json()
            report = result["explanation"]
            copied = False
            if report["status"] == "available":
                page.get_by_role("button", name="Copy fix").click()
                copied = page.evaluate("navigator.clipboard.readText()") == report["remediation"]
                if not copied:
                    raise RuntimeError("The clipboard did not match the saved guidance.")
            observed.append({"case": label, "decision": result["decision"], "score": result["score"],
                             "model_flagged": result["model_flagged"], "pending_seen": pending,
                             "seconds_to_result": elapsed, "guidance": report["status"], "clipboard": copied,
                             "cwes": sorted({item["cwe"] for item in static_items})})
            page.screenshot(path=args.output / (label + "-dark.png"), full_page=True, animations="disabled")
            page.get_by_role("button", name="Switch to light theme").click()
            page.screenshot(path=args.output / (label + "-light.png"), full_page=True, animations="disabled")
            page.get_by_role("button", name="Switch to dark theme").click()
            page.get_by_role("button", name="New scan").click()
        browser.close()
    write_json(args.output / "evidence.json", {"health": health, "cases": observed, "invalid_rejected": 2})
    print(json.dumps(observed, indent=2))


if __name__ == "__main__":
    main()
