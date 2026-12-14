"""Browser acceptance tests with visibly marked predictions for visual coverage."""

from contextlib import contextmanager
import os
from pathlib import Path
import socket
from threading import Event, Thread
from time import monotonic, sleep

from playwright.sync_api import expect, sync_playwright
import pytest
import uvicorn

from app.main import create_app
from conftest import BENIGN, REVIEW, FixtureModel, FixtureOllama
from isvd.contracts import ContractAnalyzer
from isvd.graph import Cancelled, GraphError
from isvd.repository import Repository
from isvd.service import ScanService
from isvd.tree_graph import TreeExtractor

ROOT = Path(__file__).resolve().parents[1]


class FixtureGraph(TreeExtractor):
    def __init__(self, gate=None):
        self.gate = gate

    def batch(self, sources, cancel):
        if self.gate:
            deadline = monotonic() + 8
            while not self.gate.wait(.04) and monotonic() < deadline:
                if cancel.is_set():
                    raise Cancelled()
        if cancel.wait(.85):
            raise Cancelled()
        if any("graph_failure" in code for code in sources.values()):
            raise GraphError("The visual test simulated an extraction timeout.")
        return super().batch(sources, cancel)


class FixtureReport(FixtureOllama):
    def ready(self):
        return True

    def explain(self, source, prediction, cancel):
        return {"status": "available", "model": "phi3:mini", "lines": [2], "evidence": ["strcpy(out, name);"],
                "summary": "The copy does not receive the writable capacity of the destination.",
                "remediation": "Pass the writable capacity to this function and use a bounded copy.",
                "suggested_code": "#include <stdio.h>\nvoid copy_name(char *out, size_t capacity, const char *name) {\n"
                                  '    if (out && name && capacity) snprintf(out, capacity, "%s", name);\n}'}


@contextmanager
def browser_server(service):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        config = uvicorn.Config(create_app(service), log_level="error", access_log=False)
        server = uvicorn.Server(config)
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 8
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(.03)
            assert server.started
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(timeout=10)


def launch(playwright):
    channel = os.getenv("ISVD_BROWSER_CHANNEL", "msedge" if os.name == "nt" else "")
    options = {"channel": channel} if channel else {}
    return playwright.chromium.launch(headless=True, **options)


@pytest.mark.browser
@pytest.mark.parametrize("theme", ["dark", "light"])
def test_desktop_figma_states_and_history(tmp_path, theme):
    gate = Event()
    gate.set()
    service = ScanService(FixtureGraph(gate), FixtureModel(), FixtureReport(), Repository(tmp_path / "fixture.db"))
    target = ROOT / "reports" / "screenshots" / "visual-fixture" / theme
    target.mkdir(parents=True, exist_ok=True)
    with browser_server(service) as url, sync_playwright() as playwright:
        browser = launch(playwright)
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        if theme == "light":
            page.get_by_role("button", name="Switch to light theme").click()
            page.reload()
        expect(page.locator("html")).to_have_attribute("data-theme", theme)
        page.locator(".crumb span").first.evaluate("(node) => { node.textContent = 'Visual fixture'; }")

        def capture(name):
            page.screenshot(path=target / (name + ".png"), full_page=True, animations="disabled")

        source = page.get_by_role("textbox", name="C source code")
        analyze = page.get_by_role("button", name="Analyze code")
        page.get_by_role("link", name="Scan history").click()
        expect(page.get_by_text("No scans yet")).to_be_visible()
        capture("P08-empty-history")
        page.get_by_role("button", name="Start a scan").click()
        source.fill(BENIGN)
        capture("P01-paste")
        page.get_by_role("button", name="Clear code").click()
        expect(source).to_have_value("")
        analyze.click()
        expect(page.get_by_role("alert")).to_contain_text("Paste a C function")
        capture("P03-validation")

        paste = page.get_by_role("tab", name="Paste code")
        paste.focus()
        page.keyboard.press("ArrowRight")
        expect(page.get_by_role("tab", name="Upload file")).to_be_focused()
        upload = page.locator("#file")
        upload.set_input_files({"name": "review.txt", "mimeType": "text/plain", "buffer": REVIEW.encode()})
        expect(page.get_by_role("alert")).to_contain_text("ending in .c")
        upload.set_input_files({"name": "review.c", "mimeType": "text/plain", "buffer": REVIEW.encode()})
        expect(page.get_by_text("review.c", exact=True)).to_be_visible()
        page.get_by_role("button", name="Remove selected file").click()
        expect(page.get_by_text("review.c", exact=True)).not_to_be_visible()
        upload.set_input_files({"name": "review.c", "mimeType": "text/plain", "buffer": REVIEW.encode()})
        expect(page.get_by_text("review.c", exact=True)).to_be_visible()
        page.get_by_text("File preview", exact=True).click()
        expect(page.get_by_label("C file preview")).to_contain_text("strcpy")
        page.get_by_text("File preview", exact=True).click()
        capture("P02-upload")
        gate.clear()
        analyze.click()
        expect(page.get_by_role("heading", name="Analyzing your code")).to_be_visible()
        expect(page.locator("#stages .running")).to_be_visible()
        capture("P04-in-progress")
        gate.set()
        expect(page.get_by_role("heading", name="Potentially vulnerable")).to_be_visible()
        expect(page.get_by_text("GGNN score", exact=True)).to_be_visible()
        expect(page.locator("#risk-threshold")).to_contain_text("Uncalibrated")
        expect(page.get_by_role("button", name="Copy fix")).to_be_visible()
        capture("P05-flagged")
        page.context.grant_permissions(["clipboard-read", "clipboard-write"])
        page.get_by_role("button", name="Copy fix").click()
        expect(page.locator("#toast")).to_have_text("Suggested fix copied.")
        assert "snprintf" in page.evaluate("navigator.clipboard.readText()")
        page.get_by_role("button", name="New scan").click()
        source.fill(BENIGN)
        analyze.click()
        expect(page.get_by_role("heading", name="No vulnerability detected")).to_be_visible()
        capture("P06-unflagged")

        page.get_by_role("link", name="View history").click()
        expect(page.locator("#metric-total")).to_have_text("2")
        capture("P07-history")
        query = page.get_by_role("searchbox")
        query.fill("review.c")
        expect(page.get_by_role("status").filter(has_text="1 result")).to_be_visible()
        page.get_by_role("combobox", name="Filter by result").select_option("unflagged")
        expect(page.get_by_text("No matching scans")).to_be_visible()
        page.get_by_role("button", name="Clear filters").click()
        page.get_by_role("link", name="View review.c scan").click()
        expect(page.get_by_role("heading", name="Potentially vulnerable")).to_be_visible()
        page.get_by_role("link", name="View history").click()
        page.get_by_role("button", name="Delete review.c scan").click()
        expect(page.get_by_role("dialog")).to_be_visible()
        capture("P09-delete-confirmation")
        page.get_by_role("dialog").get_by_role("button", name="Cancel").click()
        expect(page.get_by_role("button", name="Delete review.c scan")).to_be_visible()
        page.get_by_role("button", name="Delete review.c scan").click()
        page.get_by_role("dialog").get_by_role("button", name="Delete scan").click()
        expect(page.locator("#metric-total")).to_have_text("1")

        page.get_by_role("button", name="New scan").click()
        failure = "int graph_failure(void) { return 0; }"
        source.fill(failure)
        analyze.click()
        expect(page.get_by_role("heading", name="Analysis failed")).to_be_visible()
        expect(page.locator("#toast")).to_be_hidden()
        capture("P10-analysis-failed")
        page.get_by_role("button", name="Back to draft").click()
        expect(source).to_have_value(failure)
        source.fill(BENIGN)
        analyze.click()
        page.get_by_role("button", name="Cancel scan").click()
        expect(page.get_by_role("heading", name="Scan cancelled")).to_be_visible()
        page.get_by_role("link", name="Model information").click()
        expect(page.get_by_role("heading", name="Active checkpoint")).to_be_visible()
        expect(page.locator("#model-metadata").get_by_text("fixture-model", exact=True)).to_be_visible()
        expect(page.get_by_text("Held-out metrics for this checkpoint are unavailable.")).to_be_visible()
        capture("model-information")
        assert not errors
        browser.close()


@pytest.mark.browser
def test_prediction_visible_during_guidance_and_persists_when_stopped(tmp_path):
    class PendingReport(FixtureReport):
        def explain(self, source, prediction, cancel):
            cancel.wait(15)
            raise Cancelled()

    repo = Repository(tmp_path / "guidance.db")
    service = ScanService(TreeExtractor(), FixtureModel(), PendingReport(), repo)
    with browser_server(service) as url, sync_playwright() as playwright:
        browser = launch(playwright)
        page = browser.new_page()
        page.goto(url)
        page.get_by_role("textbox", name="C source code").fill(REVIEW)
        page.get_by_role("button", name="Analyze code").click()
        expect(page.get_by_role("heading", name="Potentially vulnerable")).to_be_visible()
        expect(page.get_by_role("heading", name="Guidance pending")).to_be_visible()
        page.get_by_role("button", name="Stop guidance").click()
        expect(page.get_by_role("heading", name="Guidance stopped")).to_be_visible()
        page.reload()
        expect(page.get_by_role("heading", name="Potentially vulnerable")).to_be_visible()
        expect(page.get_by_role("heading", name="Guidance stopped")).to_be_visible()
        browser.close()


@pytest.mark.browser
def test_narrow_layout(tmp_path):
    service = ScanService(FixtureGraph(), FixtureModel(), FixtureReport(), Repository(tmp_path / "fixture.db"))
    directory = ROOT / "reports" / "screenshots" / "visual-fixture" / "narrow"
    directory.mkdir(parents=True, exist_ok=True)
    with browser_server(service) as url, sync_playwright() as playwright:
        browser = launch(playwright)
        page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        page.goto(url)
        page.locator(".crumb span").first.evaluate("(node) => { node.textContent = 'Visual fixture'; }")
        page.get_by_role("textbox", name="C source code").fill(BENIGN)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.screenshot(path=directory / "P01-paste.png", full_page=True)
        page.get_by_role("link", name="Scan history").click()
        expect(page.get_by_text("No scans yet")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.screenshot(path=directory / "P08-empty-history.png", full_page=True)
        page.get_by_role("link", name="Model information").click()
        expect(page.get_by_role("heading", name="Active checkpoint")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.screenshot(path=directory / "model-information.png", full_page=True, animations="disabled")
        browser.close()


@pytest.mark.browser
def test_hybrid_result_explains_disagreement_and_navigates_to_source(tmp_path):
    service = ScanService(TreeExtractor(), FixtureModel(), FixtureOllama(), Repository(tmp_path / "hybrid.db"),
                          [ContractAnalyzer()])
    with browser_server(service) as url, sync_playwright() as playwright:
        browser = launch(playwright)
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.goto(url)
        page.get_by_role("textbox", name="C source code").fill("int ratio(int div) {\n return 6 / div;\n}")
        page.get_by_role("button", name="Analyze code").click()
        expect(page.get_by_role("heading", name="Potentially vulnerable")).to_be_visible()
        expect(page.get_by_text("The GGNN score was below its threshold.", exact=False)).to_be_visible()
        expect(page.get_by_text("CWE-369", exact=False)).to_be_visible()
        page.get_by_role("button", name="Line 2").click()
        expect(page.get_by_label("Analyzed C source")).to_be_focused()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        browser.close()
