# Installation and deployment

## Windows reference configuration

Windows 11 Home x64, AMD Ryzen 5 2600, 15.9 GiB RAM, Python 3.12.10, CPU PyTorch 2.9.1, PyG 2.7.0, Temurin 21.0.13.1+2, Maven 3.9.11 and Joern C frontend 4.0.707. Ollama uses the local phi3:mini tag when installed.

Run scripts/setup.ps1 -Development for training and testing dependencies. Start scripts/launch.ps1 and use scripts/health.ps1 from another terminal. The default loopback port is 8765. Start Ollama from its project script for the optional explanation workflow. Keep the Windows terminal sessions running for the local services. Install the separate browser test runtime if Edge is unavailable and set ISVD_BROWSER_CHANNEL to the installed Chromium channel.

The Windows Python 3.12 development lock is in configs/windows-py312.lock.txt. To reproduce that environment, install CPU Torch from the PyTorch index as in setup, then install the lock with .venv/Scripts/python.exe -m pip install -r configs/windows-py312.lock.txt. The default setup pins the project's direct dependencies on Windows and Linux.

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

The repository also includes a loopback-only Docker Compose configuration. With an existing free or already licensed Docker-compatible runtime, run docker compose up --build. The checkpoint is mounted read-only. Start with the explanations profile to add an Ollama sidecar and pull the local model into its volume with docker compose --profile explanations exec ollama ollama pull phi3:mini. Confirm health from the host. Docker and WSL validation are tracked separately from the native Windows run.

## Public deployment feasibility

GitHub Pages can publish static frontend files but cannot run the graph extractor, GGNN, SQLite and Ollama service. Hugging Face lists a free CPU hardware tier, but new Docker or Gradio compute Spaces generally require a paid plan, with separate conditions for ZeroGPU. A public Space would also expose a web endpoint and require approved access control and data isolation. Colab can train a model subject to quotas and is unsuitable for the scan service. The current release uses a local loopback deployment. Public hosting is pending a suitable free service and explicit public deployment approval. [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages) · [Hugging Face Spaces](https://huggingface.co/docs/hub/en/spaces-overview) · [Colab FAQ](https://research.google.com/colaboratory/faq.html)
