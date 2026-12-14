# Stable hybrid baseline and rollback

The accepted local demonstration baseline is commit `659827c` on `development`. The active GGNN is `ggnn-4ef74e331928` at threshold `0.53`. Its safetensors SHA-256 is `4ef74e33192862407d8c628d546713299738727a96bd80cfebc63e59e1f08705`. Cppcheck 2.22.0, Clang 21.1.8, Joern 4.0.707 and the local source-contract checks contribute separate results. [Hybrid baseline evidence](../HYBRID_DETECTION_REPORT.md)

The frozen baseline accepts SQLite schema 2. Back up the current SQLite file with the SQLite backup API before using any alternate checkout or checkpoint. The earlier v1 backup is useful only when testing a v1 reader. Keep the original history and weights in their local ignored directories. The authentication and privacy boundary is the existing loopback service on port 8765.

For comparison, prepare a separate checkout at `659827c` with `scripts/setup.ps1 -Development`. Start it on a different loopback port using an empty or restored schema-compatible history. Pass the retained frozen checkpoint explicitly. To copy the live history safely before changing checkouts, run from the current project root:

~~~powershell
.venv/Scripts/python.exe -c "import sqlite3; src=sqlite3.connect('file:.runtime/history.sqlite3?mode=ro',uri=True); dst=sqlite3.connect('.runtime/history-pre-rollback.sqlite3'); src.backup(dst); print(dst.execute('PRAGMA integrity_check').fetchone()[0])"
~~~

From the baseline checkout, run:

~~~powershell
.\scripts\launch.ps1 -Port 8766 -Checkpoint 'D:\Aans\Aans_FYP\ISVD_Project\artifacts\full' -History '.runtime\baseline-comparison.sqlite3'
.\scripts\health.ps1 -Port 8766
~~~

Verify the reported model version, detector availability, history row count and `PRAGMA integrity_check` before switching users to that process. Do not copy an open database file through an ordinary filesystem copy. The active baseline scale does not require GPU models, a cloud account or a new schema. Research checkpoints should remain opt-in until independently evaluated and reviewed.
