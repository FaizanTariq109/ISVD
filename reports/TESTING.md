# ISVD verification

| Check | Command | Evidence |
| --- | --- | --- |
| Backend unit and integration tests | .venv/Scripts/python.exe -m pytest -q -m "not browser" | Input limits and UTF-8 decoding, PyG shape, thresholding, mocked explanation, repository rollback and cascade, API behavior, worker cancellation, and real Joern and GGNN inference |
| Desktop and narrow browser states | .venv/Scripts/python.exe -m pytest -q -m browser | Edge runs in reports/screenshots/visual-fixture. Desktop covers P01–P10 in each theme. Narrow layout checks 390 CSS pixels. |
| Runtime sanity | .venv/Scripts/python.exe -m pip check | Checks installed dependency compatibility |
| Dependency audit | .venv/Scripts/python.exe -m pip_audit --local --skip-editable | Python advisories only. Tool binaries, OS and Java advisories require separate review. |
| Static checks | .venv/Scripts/python.exe -m ruff check . and node --check app/static/app.js | Python lint and JavaScript syntax |
| Real extraction bridge | Maven package and tests/test_integration.py | Joern C frontend and overlay code actually run. Temporary source cleanup is asserted for an isolated test directory. |
| Held-out operating point | .venv/Scripts/python.exe -m evaluation.run --checkpoint artifacts/full | See reports/EVALUATION.md |

The Playwright state sweep uses visibly labeled fixtures for both labels, explanation and an injected extraction failure. Only live-component runs establish model output, local explanation, and measured system latency. The five-person task study and Product Owner acceptance are external review tasks.

The isolated Windows Python 3.12 environment passed 28 tests and skipped one live Phi-3 Mini test while the model was downloading. Browser checks include actual clipboard copying, persistent theme, keyboard tabs and modal cancellation, follow-up history retrieval, and narrow layout overflow. The isolated environment reported no broken requirements and no known Python advisories. See the lock under configs and the current run status in OVERNIGHT_REPORT.md.

The final checkpoint completed loopback browser runs with both real result labels. Separate screenshots preserve the synthetic test scans and representative held-out examples. The selected unbounded-copy fixture was an observed false negative. The source text is local in the app history and those screenshots remain outside Git.

The installed Windows runtime passed all 32 tests with both Joern and Phi-3 Mini available. The suite covers bounded excerpts, unique selectable quotes, and the latency exporter keeping statuses alongside stage durations. Warnings are from upstream PyG distributed imports and Starlette's TestClient adapter. The final environment passed pip check. The Python dependency audit reported no known advisories.

The live flagged browser case produced an excerpt-grounded Phi-3 report and verified that the copied fix matched the saved SQLite guidance. A prior run of the same case reached its explanation deadline and retained the classifier result. The current evidence is in reports/screenshots/live/demo-evidence.json. See .tools/live-ui-completion.log for the execution output.
