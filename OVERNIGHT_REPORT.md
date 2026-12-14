# Overnight report

## 15 December 2026 FYP 1 V4 research checkpoint

- Kaggle verification is complete. Private Tesla T4 version `382877831` completed 502 updates on 4,015 length-matched training functions. Development validation F1 was 0.1068 at FPR 0.2454. The archive export failed after training. The repaired retry `382881881` is queued and currently shows no saved output. Colab recovered a free T4 and began separate V4 synthetic and transfer experiments using code at `a8f837d`. [V4 report](MODEL_RESEARCH_V4_REPORT.md)
- Finished project-disjoint shortcut controls and source-preserved Juliet audits. Formatting alone reached real development F1 0.1680. On synthetic validation, declarations alone reached F1 1.0000 and names and comments also performed strongly. The stable GGNN preserved its scores on all covered indentation, comment-removal and conservative parameter-renaming variants, with only two cases eligible for renaming. [V4 evidence](reports/research-v4/)
- Verified both MegaVul shards locally. The real pair audit retained 161 training, 23 calibration and 21 validation pairs. The original GGNN ranked 10 of 20 fully covered pairs correctly and the dependency-aware GGNN ranked seven. Both had zero fully correct pairs at their retained thresholds. The Big-Vul SHA-256 still matches its commitment. The hybrid application is healthy and both SQLite integrity checks passed, with all 41 original scans in 43 current rows. FYP 2 acceptance remains pending. [Real pair evidence](reports/research-v4/pair-baselines.json)
- The first Colab body-only synthetic trial completed 256 updates, reached F1 0.8875 and produced a verified archive inside the private runtime. A workstation copy remains unverified. The category-aware synthetic run, warm transfer and four real-pair objectives were queued in the same private notebook. [GPU evidence](reports/research-v4/colab-juliet-ablations.json)
- The verified suite passed 75 tests in 115.71 seconds with two upstream deprecation warnings. Ruff, JavaScript syntax and Git whitespace checks passed. The local test log is `.tools/research-v4-post-pair-tests.log`.

## 14 December 2026 FYP 1 V3 research checkpoint

- Ran actual free Colab Tesla T4 fine-tuning on 14,319 grouped functions and a 4,015-function matched-size control. Their selected development F1 values were 0.1789 and 0.1806. A token-and-line-count control reached F1 0.1933 and FPR 0.0404, with recall 0.1797. Prepared a length-matched dataset with the same positive support and evaluation folds for the next GPU allocation. [Matched research results](MODEL_RESEARCH_V3_REPORT.md#matched-controls-and-the-length-confound)
- Completed two synthetic GPU trials and a synthetic-to-real warm start. The original synthetic linkage cue perfectly separated validation labels. The corrected Juliet protocol tied all 1,108 pairs under that rule. The real one-epoch warm start detected 19 of 128 positives and returned 185 false positives, with average precision 0.0918. GPU evaluation of the corrected synthetic protocol is pending allocation. [Synthetic and context evidence](MODEL_RESEARCH_V3_REPORT.md#synthetic-evidence-and-project-context)
- Replayed five real validation pairs across five projects. The original GGNN ranked three pairs correctly and the dependency-aware GGNN ranked one correctly. The frozen thresholds returned zero fully correct pairs for both. Clang lacked context on all ten functions. [Paired detector results](reports/research-v3/pair-baselines.json)
- Used genuine local LLVM-MinGW headers to complete static analysis of the pinned cJSON translation unit. Three of five isolated functions still required project context. The live hybrid passed health checks with `ggnn-4ef74e331928`, Joern, Cppcheck, Clang, source contracts and Phi-3 Mini. Both SQLite files passed integrity checks and all 41 original scans are present among 43. The Big-Vul reservation's SHA-256 matches its commitment. [Local baseline](docs/STABLE_HYBRID_BASELINE.md)
- Colab declined a new GPU backend because of usage limits. Kaggle requires phone verification for GPU and Internet. The selected expanded checkpoint archive was checksummed in the prior runtime. Workstation transfer and current remote availability remain unverified. The notebook can mirror and restore hashed epochs from an already accessible private directory. [GPU training guide](GPU_TRAINING_GUIDE.md)
- The next executable GPU profile is `length-matched-weighted`. The audited local index is `data/research-v3/length-matched-index.json` and the corrected synthetic manifest is `data/research-v2/manifests/juliet-v3-pairs-v2.json`. The notebook reconstructs both from pinned public data. CUDA replay of per-CWE and neural pair scores still needs an available checkpoint and GPU runtime. [V3 notebook](training/ISVD_GPU_Research_V3.ipynb)
- The full suite passed 70 tests in 87.24 seconds with two upstream deprecation warnings. Ruff, browser JavaScript syntax and Git whitespace checks passed. The local test log is `.tools/research-v3-final-pytest.log`.
- The independent F1 ≥ 0.70 and FPR ≤ 0.25 gate remains open. FYP 2 usability sessions, Product Owner sign-off and academic approval remain pending. [V3 research report](MODEL_RESEARCH_V3_REPORT.md)

## 14 December 2026 GPU research checkpoint

- Verified the stable hybrid on port 8765 with trained checkpoint `ggnn-4ef74e331928`, all three local static detectors and Phi-3 Mini ready. SQLite integrity returned `ok` and all 41 baseline scans were found in the current 43 rows. The result view identifies the GGNN score and its uncalibrated status. Guidance keeps detected evidence and advises checks specific to the reported CWE.
- The free Colab Tesla T4 completed the smoke, matched encoder and context trials, and the full-development UniXcoder run. The latter used 4,015 training and 4,934 validation functions, performed 502 GPU updates and reached validation F1 0.1899 at FPR 0.1662. The strongest matched standalone F1 was 0.2000 for CodeBERT, with 6 of 34 positives detected. Its adapter reloaded and reproduced the same metrics. The validation fusion study found weak and uncertain improvements. The live detector remains the stable hybrid. [GPU training guide](GPU_TRAINING_GUIDE.md) · [Research report](MODEL_RESEARCH_V2_REPORT.md)
- Verified the published `evaluation.research_v2_scores` command on the retained T4 with the archived CodeBERT epoch. The 1,024 predictions reproduced F1 0.2000 and FPR 0.0202. The full-development and fusion evidence is in the pushed milestone `cf3fd5f`.
- Acquired and verified the three proposed datasets. Big-Vul holds 9,629 sealed external functions with 569 positives, and Juliet is kept separate as synthetic material. Prior independent cohorts stayed closed. The published `development` commits include pipeline setup `412199f`, reservation `7e3f967`, matched baseline evaluation `05175be` and GPU validation evidence `9f0d367`.
- Latest full test command passed 61 tests with two upstream deprecation warnings. `.tools/research-v2-final-tests.log` contains the run output. The native browser replay in `reports/screenshots/research-v2-live` exercises the grounded guidance and guarded counterpart against separate SQLite history. The independent quality gate, five-person usability study, Product Owner sign-off and academic approval are open.
- Kaggle requires account phone verification for internet and GPU access. Colab created hashed checkpoint archives in its runtime Files panel. The browser's download actions did not surface a completed workstation transfer. Keep the active notebook available for download, or reproduce the checkpoint on an available free GPU if its runtime expires. [Private Colab notebook](https://colab.research.google.com/drive/1E2YHBdFp5dlhVmf-kkvQYv_-YibSIOVm)

## 14 December 2026 continuation

- Restored the local hybrid app and Phi-3 Mini after the machine session changed. The app is on [127.0.0.1:8765](http://127.0.0.1:8765) with the frozen `ggnn-4ef74e331928` checkpoint and all three static detectors configured. The previous hybrid milestone and independent evaluation were pushed at `2a386e3`.
- The matched Devign dependency study used 1,023 training and 256 validation graphs. Adding typed dependencies changed GGNN F1 from 0.3696 to 0.3587 and ROC-AUC from 0.5352 to 0.5444. The experimental checkpoint was tested in a separate localhost process with its own history. [Experimental results](HYBRID_DETECTION_REPORT.md#14-december-representation-follow-up)
- Clang completed 3 of 48 sampled Devign validation functions and lacked project declarations or types on 45. The result panel now shows the context limitation while keeping the other detector results available. The audit log is `.tools/dec14-clang-context-audit.log`.
- The complete current suite passed 52 tests in 160.43 seconds with two dependency warnings. The baseline GGNN and analyzers were available on loopback after the update. The test log is `.tools/dec14-final-verified-suite.log`.
- The checksum-verified UniXcoder CPU probe completed on 384 training and 192 validation examples. The encoder-only configuration achieved 0.4234 F1 and 0.2150 FPR. The combined graph/encoder configuration achieved 0.3609 F1 and 0.2243 FPR. The benchmarks used validation only. Evidence is `reports/hybrid/unixcoder-graph-probe.json` and `.tools/dec14-unixcoder-probe.log`.

## Hybrid detection follow-up

- Started from `106d9eb` and preserved the frozen GGNN and its earlier results. Exact replay from read-only history reproduced eight scores and all AST/CFG graphs. Native analyzers and contract checks recovered four reported misses and kept all four safer cases below review. These cases guided development.
- Built the Joern dependency overlay, extracted Cppcheck and Clang into `.tools`, and added verdict provenance, static evidence, partial outcomes, history migration and grounded asynchronous guidance. Core application commit `9f30701` was pushed to `origin/development`. The full suite passed 51 tests. The final live replay showed a flagged divisor result in 8.000 seconds with an available grounded report and clipboard match, plus the guarded counterpart and two invalid inputs. The local v2 database and the retained SQLite v1 backup each passed integrity checks with all 41 original rows.
- The new PrimeVul project complement evaluated 60 functions, including three positives. Hybrid F1 was 0.1818 and FPR was 0.1228. The commit complement evaluated 123 functions, including 24 positives. Hybrid F1 was 0.2128 and FPR was 0.1818. Hybrid recall matched the neural baseline on both and false alarms increased. Clang completed on four of 188 reserved functions, so its independent metrics remain unreported.
- The Devign dependency feature probe reached validation F1 0.4276 with the auxiliary relationships and 0.3857 without them. The original deployed weights were preserved. The complete Juliet transfer, larger cloud training, public hosting, academic approval, usability sessions and final release acceptance remain open.
- Exact commands and evidence are in [Hybrid detection](HYBRID_DETECTION_REPORT.md). Local logs are `.tools/hybrid-regression-final.log`, `.tools/hybrid-manual-final.log` and `.tools/hybrid-live-final.log`. Browser evidence is under `reports/screenshots/hybrid-final`.

Updated 13 December 2026, Asia/Karachi. The native development build is verified. Formal release acceptance remains open. See [Final readiness](FINAL_READINESS_REPORT.md) for current evidence and exact reproduction commands.

## Readiness follow-up

- Preserved baseline commit `e1f702b` and checkpoint `ggnn-4ef74e331928`. Both existing weight copies match `4ef74e33192862407d8c628d546713299738727a96bd80cfebc63e59e1f08705`. Candidate `ggnn-c9fad8d4f95d` and its trainer state are under `artifacts/research/full-compact`.
- Completed the five-configuration pilot and full compact refit. Validation F1 was 0.4026 baseline and 0.4275 compact. The independent subset has 1,511 functions and 31 positives. Baseline F1, recall and FPR were 0.0545, 0.1935 and 0.1236. Compact measured 0.0674, 0.2903 and 0.1534. The model F1 gate remains unmet. [Model experiments](reports/MODEL_EXPERIMENTS.md) · [Dataset audit](docs/DATASET_AUDIT.md)
- Finished early classification with separate guidance, history fallback, a real Model page, editor position, and file preview. The latest full test suite passed 37 tests in 82.39 seconds. See `.tools/readiness-pytest-recheck.log` and `reports/screenshots/visual-fixture`.
- The four-case real browser run saved all classifications. The updated warm replay showed the flagged result and pending guidance in 4.140 seconds, returned excerpt-grounded guidance in a 37.556-second guidance stage, and verified the clipboard. The other result appeared in 2.953 seconds. A cold replay exhausted the 52-second guidance deadline and preserved its prediction. See `.tools/readiness-warm.log`, `.tools/readiness-short-prompt.log` and `reports/screenshots/readiness-warm`.
- The native service is at [127.0.0.1 port 8765](http://127.0.0.1:8765). Verified alternate compact checkpoint launch using `scripts/launch.ps1 -Port 8766 -Checkpoint artifacts/research/full-compact -History .runtime/candidate-demo.sqlite3`. Docker Compose checks covered syntax and local settings. Docker/WSL execution and public hosting remain open. [Deployment](docs/DEPLOYMENT.md)
- The [five-person study packet](docs/USABILITY_STUDY.md), [acceptance checklist](docs/ACCEPTANCE_CHECKLIST.md) and [model card](docs/MODEL_CARD.md) are prepared. Recruitment, study sessions and sign-off remain pending.
- The frozen CodeBERT CPU probe completed on 384 training and 192 validation samples, with validation F1 0.3582, FPR 0.2336 and ROC-AUC 0.5001. Verified milestones were pushed to `origin/development`, including model research `8b09dd5`, application workflow `86135d9` and the readiness package `f82d492`.
- The new 20-case detection-only timing completed all scans at 2.233 seconds median and 2.451 seconds p95 for Joern plus inference. Evidence is `.tools/readiness-latency-detection.log` and `reports/evaluation/latency-readiness-detection.json`.
- The flagged timing run saved all 20 predictions and returned 17 grounded reports, with three deadline fallbacks. End-to-end timing across all 20 was 32.266 seconds median and 55.128 seconds p95. See `.tools/readiness-latency-flagged.log` and `reports/evaluation/latency-readiness-flagged.json`.

## Original development baseline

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
