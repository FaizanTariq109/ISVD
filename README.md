# ISVD

ISVD now runs a hybrid review pipeline with the existing GGNN, local static analyzers and source-contract checks. The results keep the model score, evidence and detector status visible. See the [hybrid detection report](HYBRID_DETECTION_REPORT.md) for the manual replay and evaluation protocol.

Intelligent Software Vulnerability Detection is a local web application for function-level C security triage. Joern extracts syntax and control flow, a trained relational GGNN scores the function, and local Phi-3 Mini can suggest remediation for flagged results. SQLite stores completed scans on the same device.

## Run on Windows

Install Python 3.12 x64. From the project root in PowerShell:

~~~powershell
.\scripts\setup.ps1 -Development
.\scripts\setup-analyzers.ps1
.\scripts\launch.ps1
~~~

Open [the local workspace](http://127.0.0.1:8765). In a second terminal, run .\scripts\health.ps1 to check the graph extractor and model. Setup builds the Joern extractor and installs packages in .venv. The host's Java settings stay untouched. The UI opens with an explicit unavailable status until a compatible model is present. Use the existing local artifact if available, or reproduce it using the [training guide](docs/TRAINING.md).

Optional local explanation setup uses a separate terminal for the server and the pull:

~~~powershell
.\scripts\ollama.ps1 Install
.\scripts\ollama.ps1 Serve
# Run in another PowerShell session after the server is ready.
.\scripts\ollama.ps1 Pull
~~~

Phi-3 Mini runs without sending scans outside the machine. Its local weighting artifact is about 2.2 GB. Classification and history remain available if explanations are disabled or unavailable. [Phi-3 Mini model](https://ollama.com/library/phi3) · [Ollama Windows setup](https://docs.ollama.com/windows)

## Use the scanner

Paste one C function or upload a UTF-8 .c file of at most 64 KiB. Select **Analyze code** to follow extraction and classification. The result opens when SQLite saves it, and optional guidance continues locally. The model score is uncalibrated, and a below-threshold result can miss a vulnerability. The **Model** page shows evaluations associated with the active checkpoint.

Select **Scan history** to filter and reopen stored results. Deletion removes the selected source, prediction and report in one transaction.

## Evidence and guides

- [Overnight report](OVERNIGHT_REPORT.md) and [requirements traceability](docs/REQUIREMENTS_TRACEABILITY.md)
- [Architecture and database design](docs/ARCHITECTURE.md) and [API](docs/API.md)
- [Installation and deployment](docs/DEPLOYMENT.md), [training and data](docs/TRAINING.md), and [evaluation](reports/EVALUATION.md)
- [Test evidence](reports/TESTING.md) and [user manual, demo and viva](docs/USER_AND_VIVA.md)
- [GPU training guide](GPU_TRAINING_GUIDE.md), [V2 research report](MODEL_RESEARCH_V2_REPORT.md) and [stable rollback](docs/STABLE_HYBRID_BASELINE.md)
- [Final readiness](FINAL_READINESS_REPORT.md), [dataset audit](docs/DATASET_AUDIT.md), [model card](docs/MODEL_CARD.md) and [experiments](reports/MODEL_EXPERIMENTS.md)
