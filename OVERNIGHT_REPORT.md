# Overnight report

Updated 13 December 2026, Asia/Karachi. The local application is verified. Formal release acceptance remains open.

| Milestone | Status | Evidence |
| --- | --- | --- |
| P0 | Passed | SRS, ten mockups and three embedded images reviewed. Native Windows audit, Java/Joern, PyTorch and PyG smoke checks passed. |
| P1–P3 | Passed | 22,149 retained from 27,318 Devign rows. Full extraction yielded 22,046 graphs and 103 unsupported functions with zero batch failures. |
| P4–P5 | Passed for training and evaluation | The full CPU run selected ggnn-4ef74e331928. On 3,123 held-out graphs it achieved F1 0.3668 and FPR 0.2590. Both provisional quality targets were missed. |
| P6 | Passed | Ollama 0.40.22 and Phi-3 Mini ran locally. Three final grounded text trials passed, including the prompt-shaped comment. |
| P7 | Passed | Loopback scan API, transactional SQLite, cancellation and stage status tested. |
| P8 | Passed | Ten mocked UI states captured per desktop theme and two narrow views. |
| P9–P10 | Passed for local verification | Real Joern, GGNN and Phi-3 Mini tests, live clipboard workflow, and two twenty-case latency runs. The bounded-profile flagged run saved all 20 predictions and returned 18 explanations. |
| P11 | Partial | Windows deployment verified at http://127.0.0.1:8765 using the frozen checkpoint ggnn-4ef74e331928. Public hosting and formal team acceptance remain open. |

## Evidence and resume

- Data audit used training.data audit. See data/split.json and .tools/dataset-audit.log. The agreed reference run uses Temurin 21, Windows Joern 4.0.707, PyTorch 2.9.1 CPU and PyG 2.7.0.
- Pilot training used 186 training and 34 validation graphs. Validation F1 was 0.5385 and FPR 0.2105 at threshold 0.49. The 4,096 selection trained on 2,964 graphs, used 534 for validation, and selected epoch 1 by validation loss with F1 0.2545 and FPR 0.1429 at threshold 0.53. These are validation results.
- A live API scan with the 4,096 experiment returned 0.4826 for bounded.c and 0.4536 for the deliberately review-worthy copy function. Both had no vulnerability detected, so the latter illustrates a false negative on the synthetic fixture. Both results persisted under the local SQLite database. The exact run log is .tools/live-4096.log.
- Final test command was .venv/Scripts/python.exe -m pytest -q. It passed 32 tests with two upstream deprecation warnings. See .tools/reporting-fix-suite.log. Ruff, Node syntax checks, pip check and pip-audit passed. Screenshots are in reports/screenshots/visual-fixture. The 20 desktop frames use labeled fixtures for prediction, explanation and failure, with two additional narrow frames.
- Full training finished on 16,035 training and 2,888 validation graphs. The commands are training.data graphs and training.train --output artifacts/full --epochs 14 --patience 4 --batch-size 32 --threads 6. Early stopping completed seven epochs and selected epoch 3 under the validation FPR cap. Evaluation ran with evaluation.run --checkpoint artifacts/full --case-output data/full-demo-cases.json. Metrics, plots and class counts are in [reports/EVALUATION.md](reports/EVALUATION.md). The inference pair is in artifacts/current and the original training state is under artifacts/full.
- The native detector's graph extraction and classification measured 1.78 s median and 1.93 s p95 across 20 supported held-out functions. The benchmark was detection-only. See .tools/final-detection-latency.log.
- The frozen checkpoint completed real browser scans for both outcomes. The two selected held-out demonstrations scored 0.6158 and 0.5253 at threshold 0.53. Both fixtures submitted for synthetic review scored below threshold, including the unbounded copy. The screenshot and API evidence is under reports/screenshots/live-before-phi3.
- Phi-3 Mini is installed as local Q4_0, 3.8B. Ollama reports manifest digest 4f222292793889a9a40a020799cfd28d53f3e01af25d48e06c5e708610fc47e9. The initial transfer stalled and the official registry ranges were recovered and verified by SHA-256. The initial repair output exposed a pointer-capacity error, so final suggestions are copyable text. The three final explanation-only outputs are in reports/evaluation/explanations.json. The comment instruction marker was absent from the outputs.
- This run used evaluation.explanations for the standalone explanation audit, evaluation.browser_demo --cases data/full-demo-cases.json for the live browser integration, and evaluation.latency --checkpoint artifacts/full --explain --output reports/evaluation/latency-flagged.json for flagged timing.
- The long held-out flagged case reached the explanation deadline with the original prompt. The bounded profile returned an excerpt-grounded report in 34.82 seconds for the explanation stage. Copy fix matched the stored remediation. The current screenshots and evidence are in reports/screenshots/live and .tools/live-ui-completion.log.
- The first twenty-case flagged benchmark completed every prediction and had p95 54.12 seconds. Its explanation-availability count is unknown because the exporter overwrote its status with its stage duration. After the evidence constraint and memory-profile changes, the bounded run saved all 20 predictions and returned 18 explanations. The two timeouts kept their predictions. Median end-to-end latency was 38.38 s and p95 was 54.10 s. The corrected local report is reports/evaluation/latency-flagged-corrected.json. All 20 status entries were recovered from .tools/final-flagged-choice.log and matched against the original durations and fallback reasons. The exporter now preserves the two fields separately.
- A fresh two-case flagged smoke run verified the corrected exporter. Both predictions completed and both explanations were counted in reports/evaluation/latency-reporting-smoke.json. The loopback health check reported Joern, the trained GGNN and Phi-3 Mini ready after restoring the services.
- Original academic inputs, Devign source, weights, local screenshots and runtime data stay outside Git. The public remote had zero refs at audit. The audit, application, evaluation and resource-profile commits ce99bc2, 615476a, 16776d6 and 6d34c7d were pushed to origin/development. The public development ref was checked after push.
- SRS deviations are recorded in DECISIONS.md. The five actual usability participants and formal Product Owner acceptance require the project team. Public hosting is scoped in docs/DEPLOYMENT.md.

## Windows reproduction commands

~~~powershell
./scripts/setup.ps1 -Development
./.venv/Scripts/python.exe -m training.data download
./.venv/Scripts/python.exe -m training.data audit
./.venv/Scripts/python.exe -m training.data graphs
./.venv/Scripts/python.exe -m training.train --output artifacts/full-reproduction --epochs 14 --patience 4 --batch-size 32 --threads 6
./.venv/Scripts/python.exe -m evaluation.run --checkpoint artifacts/full-reproduction --output reports/reproduction
./.venv/Scripts/python.exe -m pytest -q
./.venv/Scripts/python.exe -m ruff check .
node --check app/static/app.js
./.venv/Scripts/python.exe -m pip check
./.venv/Scripts/python.exe -m pip_audit --local --skip-editable
~~~

The completed run is preserved under artifacts/full. The command above uses another training directory. Run ./scripts/launch.ps1 for the activated artifact in artifacts/current. Use ./scripts/health.ps1 from another terminal. Ollama's project script supports Install, Serve and Pull. The benchmark commands below use the checked checkpoint and private local reports.

~~~powershell
./.venv/Scripts/python.exe -m evaluation.latency --checkpoint artifacts/full
./.venv/Scripts/python.exe -m evaluation.latency --checkpoint artifacts/full --explain --output reports/evaluation/latency-flagged.json
./.venv/Scripts/python.exe -m evaluation.explanations
./.venv/Scripts/python.exe -m evaluation.browser_demo --cases data/full-demo-cases.json
~~~
