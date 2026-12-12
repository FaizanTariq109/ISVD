# Progress

## 13 December 2026

- Read full master mandate and SRS v1.0, including all tables, headers, appendices and three embedded images. Inspected P01–P10 originals via local contact sheets.
- Local directory had no Git history. GitHub API confirmed public empty repository, and git ls-remote succeeded with zero refs. Initialized development with the supplied remote. Academic inputs and runtime data are ignored.
- Audited AMD Ryzen 5 2600 (6 cores, 12 threads), 15.9 GiB RAM, GTX 1060 (3 GiB, driver 582.78), about 21.8 GiB free on the project drive, Python 3.12.10, Git 2.55, system Java 8 and no installed WSL distribution. Native Windows tooling is the preferred runtime.
- Started bounded project-local downloads for CPU PyTorch, Temurin 21, Joern 4.0.707 and Ollama 0.40.22. Verify hashes and smoke tests before marking any ready.
- Installed PyTorch 2.9.1+cpu, PyG 2.7.0, JDK 21.0.13.1+2 and Maven 3.9.11. Built the Joern Maven C frontend and ran a real export with 14 nodes, 13 AST edges and 9 CFG edges. Stopped the redundant all-language Joern ZIP and full GPU Ollama ZIP downloads after identifying smaller official payloads.
- Downloaded all three pinned Devign parquet files. The grouped audit retained 22,149 of 27,318 rows. Split counts were 16,109 training, 2,902 validation and 3,138 test. The split digest is a843b93496af4771b5d06db6b2488af4936b3bf5dbb1da2f9c75e2b6866caa6c.
- Extracted all 256 Joern pilot graphs. The pilot trained on 186 and validated on 34. Early stopping selected epoch 1 at threshold 0.49 with validation F1 0.5385 and FPR 0.2105. Pilot checkpoint is artifacts/pilot and the 36 pilot test graphs were held out.
- Started incremental 4,096-function extraction and CPU training. Logs are .tools/graphs-4096.log and .tools/train-4096.log. The project-local loopback app initially uses the pilot checkpoint until the larger artifact is ready.
- The intermediate run selected epoch 1 with 2,964 training and 534 validation graphs. The app was started on loopback with ggnn-9ddcaa9885f6. Both fixed synthetic submissions completed and persisted. The potential copy issue scored below this checkpoint's threshold.
- Started full graph extraction, preserving the sample caches. Full training will select by validation F1 under the validation FPR constraint, based on the observed metric divergence in the intermediate validation curves.
- The Playwright suite passed both desktop themes and a narrow viewport after a timing fixture was fixed. The 20 fixture-based desktop frames and two narrow frames are preserved locally.
- A dependency audit prompted upgrades of FastAPI, Starlette, filelock, pip, setuptools, pytest and PyArrow. Updated the static asset routing to an allow-list and removed the unused multipart package. The fresh environment and final audit are running.
- Local Ollama 0.40.22 uses the published CPU library payload and loopback. Cloud features are disabled. The Phi-3 Mini pull is still in progress.
