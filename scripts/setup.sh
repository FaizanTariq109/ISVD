#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip==26.3.1 setuptools==84.2.1
.venv/bin/python -m pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pip install -e . --no-deps
mvn -B --no-transfer-progress "-Dmaven.repo.local=$PWD/.tools/maven-repository" -f joern/pom.xml package
