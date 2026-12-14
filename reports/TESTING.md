# ISVD verification

The GPU research cycle passed 61 tests with two upstream deprecation warnings. Coverage includes GPU window packing, class pooling and threshold constraints, frozen test commitments, project-level calibration and bootstrap logic, Clang input diagnostics and the uncalibrated GGNN score label in both themes. The native Edge replay used separate SQLite history on port 8766. It checked two invalid inputs, grounded `CWE-369` guidance and clipboard equivalence, and an unflagged guarded counterpart. Local outputs are under `reports/screenshots/research-v2-live`. SQLite integrity and preservation of the 41 original scans were checked against the primary history read-only. [V2 research report](../MODEL_RESEARCH_V2_REPORT.md)

The 14 December continuation passed 52 tests. It verified typed Joern checkpoint compatibility, a real Clang result and a missing-project declaration diagnostic. The earlier real browser replay verified separate detection evidence, source-line navigation, both themes, invalid-input rejection and clipboard parity with grounded local guidance. See [Hybrid detection](../HYBRID_DETECTION_REPORT.md#application-verification).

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

## Readiness verification

The newest native Windows suite passed 37 tests in 82.39 seconds with two upstream deprecation warnings. It verified checkpoint round-tripping, digest-matched model metadata, guidance queue bounds, classification during pending guidance, queued deletion, stop and restart recovery. It exercised real Joern, the active checkpoint and Phi-3 Mini grounding. It also captured ten reference states and the Model page in both desktop themes, with a separate narrow model page and a pending-guidance check. See `.tools/readiness-pytest-recheck.log` and `reports/screenshots/visual-fixture`.

In the four-case live browser run, all classifications saved, with a browser result range of 2.969 to 5.984 seconds. A separate replay showed the flagged result and pending guidance in 4.141 seconds and the unflagged result in 2.938 seconds. The flagged guidance reached its deadline and the classification remained saved. The real Model page was captured in both themes. These integration samples accompany the earlier 20-case benchmark. See `.tools/readiness-live.log`, `.tools/readiness-heldout.log` and `reports/screenshots/readiness-heldout`.

The shortened prompt and 1,400-byte context passed a warm-model browser replay. The flagged result displayed after 4.140 seconds. Local guidance took 37.556 seconds and the clipboard matched the saved remediation text. Reviewing the output showed a field-validation hypothesis and generic error-handling advice. The semantics of the hypothesized issue remain unverified. The cold replay reached its deadline and retained the prediction. See `.tools/readiness-warm.log`, `.tools/readiness-short-prompt.log` and `reports/screenshots/readiness-warm`.

The 20 measured detection-only cases all saved, with Joern and GGNN time at 2.233 seconds median and 2.451 seconds p95. The benchmark excludes an initial warm-up sample and records optional guidance as disabled. See `.tools/readiness-latency-detection.log` and `reports/evaluation/latency-readiness-detection.json`.

A second 20-case run sampled classifier-flagged functions and enabled the local guidance worker. All 20 classifications saved. Seventeen received a grounded report and three reached the guidance deadline. Graph and inference took 2.225 seconds median and 2.740 seconds p95. From start to final state, the median was 32.266 seconds and p95 was 55.128 seconds across all flagged cases. The 17 successful guidance cases had a 29.032-second median and a 43.053-second p95. The run omitted its initial warm-up case and retained the normal periodic Ollama unload setting. See `.tools/readiness-latency-flagged.log` and `reports/evaluation/latency-readiness-flagged.json`.
