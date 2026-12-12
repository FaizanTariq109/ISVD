# Overnight report

Updated 13 December 2026, Asia/Karachi. Build and verification are in progress.

| Milestone | Status | Evidence |
| --- | --- | --- |
| P0 | Passed | SRS, ten mockups and three embedded images reviewed. Native Windows audit, Java/Joern, PyTorch and PyG smoke checks passed. |
| P1–P3 | Partial | 22,149 retained from 27,318 Devign rows. Joern pilot and 4,096-function graph selection finished. Extraction on every retained function is underway. |
| P4–P5 | Partial | Real GGNN pilots trained and produced safetensors. Final held-out evaluation is queued behind the full CPU run. |
| P6 | Partial | Structured implementation and mocked explanation tests passed. Ollama 0.40.22 is reachable locally and phi3:mini is downloading. |
| P7 | Passed | Loopback scan API, transactional SQLite, cancellation and stage status tested. |
| P8 | Passed | Ten mocked UI states captured per desktop theme and two narrow views. |
| P9–P10 | Partial | Real Joern-to-GGNN API and browser fixture checks passed. Final live explanation, timing and clean environment checks remain. |
| P11 | Partial | Windows deployment verified at http://127.0.0.1:8765 using intermediate checkpoint ggnn-9ddcaa9885f6. Delivery and external acceptance remain open. |

## Evidence and resume

- Data audit used training.data audit. See data/split.json and .tools/dataset-audit.log. The agreed reference run uses Temurin 21, Windows Joern 4.0.707, PyTorch 2.9.1 CPU and PyG 2.7.0.
- Pilot training used 186 training and 34 validation graphs. Validation F1 was 0.5385 and FPR 0.2105 at threshold 0.49. The 4,096 selection trained on 2,964 graphs, used 534 for validation, and selected epoch 1 by validation loss with F1 0.2545 and FPR 0.1429 at threshold 0.53. These are validation results.
- A live API scan with the 4,096 experiment returned 0.4826 for bounded.c and 0.4536 for the deliberately review-worthy copy function. Both had no vulnerability detected, so the latter illustrates a false negative on the synthetic fixture. Both results persisted under the local SQLite database. The exact run log is .tools/live-4096.log.
- Test logs are .tools/tests-core-and-component.log and .tools/tests-browser.log. Screenshots are in reports/screenshots/visual-fixture. The visual report uses fixtures for the prediction, explanation and injected failure.
- Continue the full run by executing training.data graphs, then training.train --output artifacts/full --epochs 14 --patience 4 --batch-size 32 --threads 6. The pipeline is already running as of this update. Check .tools/graphs-full.log and .tools/train-full.log before restarting. Add --resume if a compatible training-state.pt exists. Evaluation uses evaluation.run --checkpoint artifacts/full --case-output data/full-demo-cases.json. Its machine-readable metrics and plots go to reports/evaluation.
- Use scripts/ollama.ps1 Pull to resume an interrupted model download. Check .tools/ollama-pull.log and the local model list first. Once ready, run the live integration tests, separate explanation review and latency benchmark.
- Original academic inputs, Devign source, weights, local screenshots and runtime data stay outside Git. The public remote had zero refs at audit. Initial local development commit is ce99bc2.
- SRS deviations are recorded in DECISIONS.md. The five actual usability participants and formal Product Owner acceptance require the project team. Public hosting is scoped in docs/DEPLOYMENT.md.
