"""Capture live UI evidence using the running local Joern and GGNN app."""

import argparse
import json
import os
from pathlib import Path
from time import monotonic

import httpx
from playwright.sync_api import expect, sync_playwright

from training.data import ROOT, load_records, write_json

SYNTHETIC = (
    ("demo-bounds.c", "int clamp_value(int value) {\n    return value < 0 ? 0 : value;\n}\n", None),
    ("demo-review.c", "void copy_name(char *out, const char *name) {\n    strcpy(out, name);\n}\n", None),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--cases", type=Path, help="Optional local held-out case selection from evaluation.run")
    parser.add_argument("--held-out-only", action="store_true", help="Skip the two synthetic submissions")
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "screenshots" / "live")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}"
    if args.held_out_only and not args.cases:
        parser.error("--held-out-only requires --cases")
    entries = [] if args.held_out_only else list(SYNTHETIC)
    with httpx.Client(base_url=url, timeout=5, trust_env=False) as client:
        health = client.get("/api/health").raise_for_status().json()
        if not health["graph_ready"] or not health["model_ready"]:
            raise RuntimeError("Start the local Joern and trained GGNN workspace first.")
        if args.cases:
            info = json.loads(args.cases.read_text(encoding="utf-8"))
            if info["model_version"] != health["model_version"] or info["partition"] != "test":
                raise ValueError("Runtime model and frozen held-out cases must match.")
            records, _, _ = load_records(ROOT / "data")
            by_id = {row.id: row for row in records}
            entries.extend((f"demo-heldout-{label}.c", by_id[key].code, label == "flagged")
                           for label, key in sorted(info["cases"].items()))

    args.output.mkdir(parents=True, exist_ok=True)
    results = []
    with sync_playwright() as playwright:
        channel = os.getenv("ISVD_BROWSER_CHANNEL", "msedge" if os.name == "nt" else "")
        browser = playwright.chromium.launch(headless=True, **({"channel": channel} if channel else {}))
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        page.context.grant_permissions(["clipboard-read", "clipboard-write"])
        page.goto(url)
        for filename, source, expected in entries:
            page.get_by_role("tab", name="Upload file").click()
            page.locator("#file").set_input_files({"name": filename, "mimeType": "text/plain",
                                                   "buffer": source.encode()})
            expect(page.get_by_text(filename, exact=True)).to_be_visible()
            started = monotonic()
            page.get_by_role("button", name="Analyze code").click()
            expect(page.get_by_role("heading", name="Vulnerability analysis results")).to_be_visible(timeout=100_000)
            result_seconds = round(monotonic() - started, 3)
            key = page.url.rsplit("/", 1)[-1]
            pending = page.locator("#guidance-progress").is_visible()
            if pending:
                page.screenshot(path=args.output / (Path(filename).stem + "-pending.png"), full_page=True)
            expect(page.locator("#guidance-progress")).to_be_hidden(timeout=120_000)
            with httpx.Client(base_url=url, timeout=5, trust_env=False) as client:
                saved = client.get("/api/history/" + key).raise_for_status().json()
                job = client.get("/api/jobs/" + key).raise_for_status().json()
            if expected is not None and expected != saved["flagged"]:
                raise RuntimeError("The reference inference disagreed with batch evaluation.")
            evidence = {item: saved[item] for item in ("filename", "flagged", "score", "threshold", "model_version")}
            evidence.update({"explanation": saved["explanation"]["status"], "times_seconds": job["stage_seconds"],
                             "browser_result_seconds": result_seconds, "guidance_pending_seen": pending})
            if saved["explanation"]["status"] == "unavailable":
                evidence["guidance_status_note"] = saved["explanation"]["reason"]
            page.screenshot(path=args.output / (Path(filename).stem + ".png"), full_page=True)
            if saved["explanation"]["status"] == "available":
                page.get_by_role("button", name="Copy fix").click()
                expect(page.locator("#toast")).to_have_text("Suggested fix copied.")
                copied = page.evaluate("navigator.clipboard.readText()")
                expected_text = saved["explanation"].get("suggested_code") or saved["explanation"]["remediation"]
                if copied != expected_text:
                    raise RuntimeError("Clipboard did not match the saved remediation.")
                evidence["clipboard_verified"] = True
            results.append(evidence)
            page.get_by_role("button", name="New scan").click()
        page.get_by_role("link", name="Scan history").click()
        expect(page.get_by_role("link", name=f"View {entries[-1][0]} scan").first).to_be_visible()
        page.get_by_role("link", name="Model information").click()
        expect(page.locator("#model-metadata")).to_contain_text(health["model_version"])
        page.screenshot(path=args.output / "model-information-dark.png", full_page=True, animations="disabled")
        page.get_by_role("button", name="Switch to light theme").click()
        page.screenshot(path=args.output / "model-information-light.png", full_page=True, animations="disabled")
        browser.close()
    write_json(args.output / "demo-evidence.json", {"health": health, "results": results})
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
