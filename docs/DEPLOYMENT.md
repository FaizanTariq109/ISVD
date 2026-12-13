# Installation and deployment

## Windows reference configuration

Windows 11 Home x64, AMD Ryzen 5 2600, 15.9 GiB RAM, Python 3.12.10, CPU PyTorch 2.9.1, PyG 2.7.0, Temurin 21.0.13.1+2, Maven 3.9.11 and Joern C frontend 4.0.707. Ollama uses the local phi3:mini tag when installed.

Run scripts/setup.ps1 -Development for training and testing dependencies from PowerShell 7. Start scripts/launch.ps1 and use scripts/health.ps1 from another terminal. The default loopback port is 8765. Start Ollama from its project script for the optional explanation workflow. Keep the Windows terminal sessions running for the local services. Install the separate browser test runtime if Edge is unavailable and set ISVD_BROWSER_CHANNEL to the installed Chromium channel.

To compare a local checkpoint or run the demo on a separate history file, launch from the project root as follows. The first command validates that both checkpoint files exist. The startup health check confirms that the runtime accepted their schema and digest. Use a separate history file for each simultaneous server process.

~~~powershell
.\scripts\launch.ps1 -Port 8766 -Checkpoint artifacts/full -History .runtime/demo-history.sqlite3
.\scripts\health.ps1 -Port 8766
~~~

The Windows Python 3.12 development lock is in configs/windows-py312.lock.txt. To reproduce that environment, install CPU Torch from the PyTorch index as in setup, then install the lock with .venv/Scripts/python.exe -m pip install -r configs/windows-py312.lock.txt. The default setup pins the project's direct dependencies on Windows and Linux.

Run `.\scripts\setup-analyzers.ps1` after the Python setup to extract the checked Cppcheck 2.22.0 and Clang 21.1.8 binaries with their dependencies into `.tools`. The analyzers expect an unelevated local account. You can point to an audited existing binary through `ISVD_CPPCHECK` or `ISVD_CLANG`. `/api/health` exposes configured detector availability. `ISVD_DETECTION_MODE=model` selects the previous decision behavior while preserving the migrated history format.

History is upgraded from SQLite schema v1 to v2 automatically. Save a private SQLite backup before upgrading and use that backup with an older checkout. Run concurrent instances with separate databases. The local Windows setup remains the reference. Public hosting requires additional OS isolation and authentication for untrusted inputs.

| Setting | Default |
| --- | --- |
| ISVD_CHECKPOINT | artifacts/current |
| ISVD_HISTORY | .runtime/history.sqlite3 |
| ISVD_EXTRACTOR | joern |
| ISVD_OLLAMA_PORT | 11434 on IPv4 loopback |
| ISVD_THREADS | 4 CPU threads |

If the app reports a missing graph component, rebuild Joern using setup and confirm JDK 21. A missing model requires the correct schema and both checkpoint files. If an explanation times out, the completed classification remains in history. Check local runtime and model availability before retrying. A busy scan releases its slot once the worker unwinds.

## Linux or WSL2

Use an existing Linux distribution with JDK 21, Maven 3.9.11 and Python 3.12. Verify JAVA_HOME, java -version and mvn -version, then run:

~~~sh
bash scripts/setup.sh
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8765 --no-access-log
~~~

The repository also includes a loopback-only Docker Compose configuration. With an existing free or already licensed Docker-compatible runtime, run `docker compose up --build`. The checkpoint is mounted read-only and SQLite lives in a named volume. Start with the explanations profile to add an Ollama sidecar. Pull Phi-3 with `docker compose --profile explanations exec ollama ollama pull phi3:mini`. Confirm health from the host. The Docker build context includes the service, graph bridge, requirements and selected aggregate reports. This Windows workstation has no Docker-compatible runtime or WSL distribution. Container and WSL execution are pending on a suitable host.

## Public deployment feasibility

Full hybrid analysis in a Linux container requires installing audited Cppcheck and Clang binaries inside that container and configuring `ISVD_CPPCHECK` and `ISVD_CLANG`. The current loopback Compose image only bundles the Joern and Python runtime for detection. Native Windows is the verified full hybrid deployment.

GitHub Pages supports a static walkthrough with synthetic examples. The real workspace requires a backend and private local storage. Render's free web service offers 512 MB RAM and ephemeral local storage, short of the pipeline's resource and persistence requirements. Hugging Face requires a paid plan to create Docker or Gradio compute Spaces, even on CPU Basic. Kaggle and Colab have quota-dependent training sessions. [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages) · [Render free limits](https://render.com/docs/free) · [Render pricing](https://render.com/pricing) · [Hugging Face Spaces](https://huggingface.co/docs/hub/en/spaces-overview) · [Kaggle notebooks](https://www.kaggle.com/docs/notebooks) · [Colab FAQ](https://research.google.com/colaboratory/faq.html)

The repository remote is public and has no project-level redistribution license file. The development branch contains source and approved aggregate evidence. Academic references, corpora, model artifacts, credentials, user scans and logs are ignored. Obtain the appropriate release and license approval before distributing a checkpoint or creating a public site. The local demo can run without external account changes. Compose provides the configuration for a private host. Public deployment remains subject to access control, data isolation, an authorized account and adequate capacity.
