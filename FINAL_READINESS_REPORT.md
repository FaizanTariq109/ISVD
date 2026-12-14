# ISVD final readiness report

**15 December 2026 FYP 1 V4 research update.** The stable hybrid is healthy with 75 passing tests and all 41 original scans present. A free Kaggle Tesla T4 fit reached development F1 0.1068 and FPR 0.2454 after matching function lengths in training. The evidence supports keeping the live detector on the frozen GGNN and hybrid policy. The independent Big-Vul cohort stays sealed and the FYP 2 usability and approval stages remain pending. [V4 research](MODEL_RESEARCH_V4_REPORT.md)

**14 December 2026 FYP 1 V3 research update.** All 70 tests passed. The stable hybrid is healthy at [127.0.0.1:8765](http://127.0.0.1:8765). Both SQLite integrity checks passed and all 41 original scans remain present. The expanded CUDA run reached validation F1 0.1789 and FPR 0.1817, with the matched-size cold run at F1 0.1806 and FPR 0.1933. The evidence supports keeping the frozen GGNN and hybrid as the live detector. The 9,629-function independent reservation stays sealed. The independent quality gate and the FYP 2 usability, Product Owner and academic milestones remain pending. [V3 research and GPU status](MODEL_RESEARCH_V3_REPORT.md) · [Stable rollback](docs/STABLE_HYBRID_BASELINE.md)

**14 December 2026 GPU research update.** The native hybrid remains the local demonstration baseline at [127.0.0.1:8765](http://127.0.0.1:8765). The latest full suite passed 61 tests. SQLite preserved all 41 original scans among 43 current entries. Full-development UniXcoder fine-tuning on the free T4 reached validation F1 0.1899 and FPR 0.1662 over 4,934 functions. CodeBERT reached 0.2000 F1 and detected 6 of 34 positives in the matched trials. The 9,629-function independent Big-Vul reservation remains sealed. The stable hybrid stays active and the independent F1 ≥ 0.70 and FPR ≤ 0.25 gate is open. The usability study, Product Owner sign-off and academic approval are pending. [Research and dataset evidence](MODEL_RESEARCH_V2_REPORT.md) · [Stable rollback](docs/STABLE_HYBRID_BASELINE.md)

**14 December continuation.** The current native hybrid app is live on [127.0.0.1:8765](http://127.0.0.1:8765), and 52 tests passed against the updated code. A matched dependency-edge study lowered Devign validation GGNN F1 from 0.3696 to 0.3587 while slightly increasing ROC-AUC. The opt-in dependency checkpoint completed a real local scan. It remains experimental. Clang now identifies missing project context in the result panel. The independent F1 gate remains open. [Representation results](HYBRID_DETECTION_REPORT.md#14-december-representation-follow-up)

On a separate 192-function validation sample, frozen UniXcoder reached 0.4234 F1 and the UniXcoder-plus-graph recipe reached 0.3609. Both remain research results. The previously evaluated independent cohorts stayed closed during the follow-up. [Encoder probe](reports/hybrid/unixcoder-graph-probe.json)

The hybrid follow-up recovered all four reported manual misses and left the four safer manual cases unflagged. Its independent F1 was **0.1818** on the new project subset and **0.2128** on the commit subset, below the provisional **0.70** target. The frozen GGNN performed slightly better on both. The full suite passed **51 tests**, including migration and partial results. The final live browser replay displayed a flagged result in **8.000 seconds**, then delivered source-grounded local guidance. Earlier scores and timing below refer to the preserved GGNN-only baseline. [Hybrid detection report](HYBRID_DETECTION_REPORT.md)

**Status as of 13 December 2026, Asia/Karachi.** The native Windows development build is operational. It supports a local FYP demonstration and documented review. The model quality gate, five-person usability study and Product Owner sign-off remain open.

## Delivered and verified

- Preserved commit `e1f702b`, the original Devign evaluation and both copies of the baseline checkpoint. Active model `ggnn-4ef74e331928` has threshold 0.53. The validation-selected compact candidate `ggnn-c9fad8d4f95d` remains available separately at threshold 0.59.
- Classification is saved before optional Phi-3 Mini guidance. The result opens while guidance is pending. Guidance has a bounded queue, independent cancellation and recovery after restart. The Model page presents digest-matched metrics, uncalibrated scores and limitations. The editor shows cursor position, and the upload flow includes a bounded preview.
- Native Windows runs Joern 4.0.707, CPU PyTorch 2.9.1, the trained GGNN, local Ollama Phi-3 Mini and SQLite. Baseline health passed on [127.0.0.1 port 8765](http://127.0.0.1:8765). The alternate launch passed with the compact checkpoint and a separate history on port 8766. Compose YAML, loopback bind and read-only checkpoint mount were checked. Docker and WSL execution require a suitable host.
- The full suite passed 37 tests with two upstream deprecation warnings. It covers real Joern, safetensors and Phi-3 Mini integration, asynchronous guidance, SQLite rollback, API boundaries, both themes, P01–P10 browser fixtures and a narrow layout. Ruff, Node syntax, `pip check` and PowerShell parser checks passed.
- With Phi-3 Mini loaded, the live held-out browser replay displayed the flagged result and pending guidance in 4.140 seconds. The 37.556-second guidance stage returned an excerpt-grounded hypothesis. Clipboard text matched the saved report. The unflagged result appeared in 2.953 seconds. A cold replay crossed the 52-second guidance deadline and kept the prediction. The returned live remediation was generic and still requires a manual review of the field and its caller contract.
- Detection-only timing completed on all 20 measured functions. Joern plus classifier time was 2.233 seconds median and 2.451 seconds p95. Warm browser timing includes the additional SQLite and polling steps.
- The separate 20-case flagged benchmark saved every classification. It returned 17 grounded guidance reports, with three deadline fallbacks. Across all 20 cases, median time through the final guidance state was 32.266 seconds and p95 was 55.128 seconds. Among the 17 available reports, those values were 29.032 and 43.053 seconds.

## Observed model quality

| Partition | Checkpoint | Supported / positive | F1 | Recall | FPR | ROC-AUC |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Devign validation | Preserved baseline | 2,888 / 1,334 | 0.4026 | 0.3231 | 0.2420 | 0.5605 |
| Devign validation | Compact candidate | 2,888 / 1,334 | 0.4275 | 0.3478 | 0.2400 | 0.5642 |
| Original Devign held-out | Preserved baseline | 3,123 / 1,366 | 0.3668 | 0.2994 | 0.2590 | 0.5546 |
| Independent PrimeVul C subset | Preserved baseline | 1,511 / 31 | 0.0545 | 0.1935 | 0.1236 | 0.7006 |
| Independent PrimeVul C subset | Compact candidate | 1,511 / 31 | 0.0674 | 0.2903 | 0.1534 | 0.6444 |

The candidate catches three additional independent positives and triggers 44 additional false positives. It also has lower independent ROC-AUC and average precision. The default remains the accepted baseline because the evidence does not support a general replacement. The candidate’s Devign test performance was left unmeasured because the original test had already been opened. Both independently measured FPRs meet the provisional cap of 0.25. The F1 ≥ 0.70 gate remains unmet.

## Reproduce on the reference host

~~~powershell
.\scripts\setup.ps1 -Development
.venv/Scripts/python.exe -m pytest -q
.\scripts\launch.ps1 -Checkpoint artifacts/full
# In another terminal
.\scripts\health.ps1
$warm = @{model='phi3:mini'; keep_alive='2m'; stream=$false; options=@{num_ctx=4096}} | ConvertTo-Json
Invoke-RestMethod 'http://127.0.0.1:11434/api/generate' -Method Post -ContentType 'application/json' -Body $warm -TimeoutSec 55
.venv/Scripts/python.exe -m evaluation.browser_demo --held-out-only --cases data/full-demo-cases.json --output reports/screenshots/readiness-heldout
.venv/Scripts/python.exe -m evaluation.latency --checkpoint artifacts/full --count 20 --output reports/evaluation/latency-readiness-detection.json
.venv/Scripts/python.exe -m evaluation.latency --checkpoint artifacts/full --count 20 --explain --output reports/evaluation/latency-readiness-flagged.json
# With the existing audited Devign graphs and independent graph cache
.venv/Scripts/python.exe -m training.experiments --full --plot reports/model-research/compact-learning.png
.venv/Scripts/python.exe -m evaluation.independent evaluate --checkpoint artifacts/research/full-compact --output reports/model-research/reproduced-candidate.json
~~~

A fresh checkout needs the local checkpoint pair, pinned data and Joern graph preparation. The optional warm-up command assumes Phi-3 Mini is installed locally. The browser demo uses the local ID selection created by `evaluation.run --checkpoint artifacts/full --case-output data/full-demo-cases.json`. Use a dedicated local history and approved teaching examples for class demonstrations. [Training](docs/TRAINING.md) · [Deployment](docs/DEPLOYMENT.md) · [User guide and viva](docs/USER_AND_VIVA.md) · [Ollama model preload](https://docs.ollama.com/faq#how-can-i-preload-a-model-into-ollama-to-get-faster-response-times)

## Evidence and open gates

| Area | Evidence or remaining work |
| --- | --- |
| SRS workflows | [Requirements traceability](docs/REQUIREMENTS_TRACEABILITY.md) and [test report](reports/TESTING.md) |
| Model investigation | [Comparative report](reports/MODEL_EXPERIMENTS.md), [dataset audit](docs/DATASET_AUDIT.md) and [model card](docs/MODEL_CARD.md) |
| Runtime and data flow | [Architecture and database](docs/ARCHITECTURE.md), [API](docs/API.md) and [deployment](docs/DEPLOYMENT.md) |
| Usability | Run the prepared five-person protocol and record actual responses. [Study materials](docs/USABILITY_STUDY.md) |
| Approval | Review model and usability results and record the Product Owner’s decision. [Acceptance checklist](docs/ACCEPTANCE_CHECKLIST.md) |
| Further modeling | Validate dataflow features or a graph/encoder hybrid on validation data and reserve a new independent gate. Larger GPU training requires an authenticated free session and quota. |
| Hosting | Native loopback verified. A private Compose deployment is prepared. Public hosting requires sufficient free compute, approved isolation and authorization. No public deployment URL was produced. [Deployment](docs/DEPLOYMENT.md) |
