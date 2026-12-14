"""Generate the private Colab or Kaggle V3 research notebook."""

import json

from training.build_gpu_notebooks import BOOTSTRAP, code
from training.data import ROOT

SETUP = '''# Select an existing private directory only if the runtime already has approved access.
import hashlib
import shutil

REAL_INDEX = REPO / 'configs/research-v3-development.json'
run('-m', 'training.acquire_v2', 'diversevul', '--out', DATA)
assert REAL_INDEX.is_file()
PRIVATE_STORE = None
if PRIVATE_STORE is not None:
    assert Path(PRIVATE_STORE).is_dir(), 'The selected private storage root must already exist.'
'''

SELECT = '''# One experiment per run. Use the same seed, windows and validation/calibration folds.
INDEX = REAL_INDEX
PROFILE = 'length-matched-weighted'
PROFILES = {
    'baseline-weighted': ['--train-cohort', 'baseline_train', '--objective', 'weighted'],
    'length-matched-weighted': ['--objective', 'weighted'],
    'expanded-weighted': ['--objective', 'weighted'],
    'expanded-focal': ['--objective', 'focal'],
    'expanded-balanced': ['--objective', 'ce', '--sampling', 'balanced'],
    'expanded-max-margin': ['--objective', 'weighted', '--pooling', 'max-margin'],
    'expanded-broad-lora': ['--objective', 'weighted', '--lora-layers', 'attention-mlp', '--lora-rank', '16'],
    'expanded-512': ['--objective', 'weighted', '--context', '512'],
    'expanded-full-finetune': ['--objective', 'weighted', '--fine-tune', 'full', '--lr', '0.00002'],
}
EPOCHS = 2
WARM_START = None  # Optional epoch from the synthetic cell. Use the baseline-weighted profile for transfer.
RUN_NAME = PROFILE  # Set a distinct name for a synthetic-to-real run.
assert not WARM_START or RUN_NAME != PROFILE, 'Give the warm-start comparison its own run name.'
if PROFILE == 'length-matched-weighted':
    INDEX = WORK / 'length-matched-index.json'
    run('-m', 'training.research_v3_length_match', '--directory', DATA, '--index', REAL_INDEX,
        '--output', INDEX, '--report', WORK / 'length-matched-audit.json')
    expected = json.loads((REPO / 'reports/research-v3/length-matched-audit.json').read_text())['index_sha256']
    assert hashlib.sha256(INDEX.read_bytes()).hexdigest() == expected, 'The length-matched split changed.'
DEST = OUTPUT / RUN_NAME
store = []
if PRIVATE_STORE is not None:
    remote = Path(PRIVATE_STORE) / RUN_NAME
    for checkpoint_manifest in sorted(remote.glob('epoch-*/checkpoint-sha256.json')):
        epoch = checkpoint_manifest.parent
        run('-m', 'training.checkpoint_store', epoch, '--copy-to', DEST / epoch.name)
    if (remote / 'training.json').is_file() and not (DEST / 'training.json').is_file():
        shutil.copyfile(remote / 'training.json', DEST / 'training.json')
    store = ['--checkpoint-store', str(remote)]
checkpoints = sorted(DEST.glob('epoch-*/checkpoint-sha256.json'))
resume = ['--resume', str(checkpoints[-1].parent)] if checkpoints else []
warm = ['--warm-start', str(WARM_START)] if WARM_START and not resume else []
run('-m', 'training.gpu_finetune_v2', '--directory', DATA, '--index', INDEX,
    '--output', DEST, '--encoder', 'unixcoder', '--context', 256, '--max-windows', 6,
    '--batch-size', 8, '--accumulation', 2, '--epochs', EPOCHS, *PROFILES[PROFILE], *store, *resume, *warm)
'''

SYNTHETIC = '''# Opt in to a grouped synthetic-only experiment.
RUN_SYNTHETIC = False
MODE = 'binary'  # Alternatives: 'pairwise', 'contrastive', 'pairwise-cwe'.
SYNTHETIC_VIEW = 'body_without_comments'  # Diagnostic ablation. 'function' retains the full source view.
SYNTHETIC_PROTOCOL = 'juliet-1.3-c-source-preserved-v4'
if RUN_SYNTHETIC:
    run('-m', 'training.acquire_v2', 'juliet', '--out', DATA)
    synthetic = WORK / 'juliet-source-pairs-v4.json'
    run('-m', 'training.juliet_pairs', '--directory', DATA, '--examples', synthetic,
        '--protocol', SYNTHETIC_PROTOCOL,
        '--report', WORK / 'juliet-source-audit-v4.json')
    synthetic_dest = OUTPUT / f'juliet-{SYNTHETIC_VIEW}-{MODE}'
    synthetic_store = ['--checkpoint-store', str(Path(PRIVATE_STORE) / synthetic_dest.name)] if PRIVATE_STORE else []
    run('-m', 'training.juliet_pretrain', '--directory', DATA, '--manifest', synthetic,
        '--real-development-index', REAL_INDEX, '--output', synthetic_dest, '--mode', MODE, '--view', SYNTHETIC_VIEW,
        '--train-pair-limit', 4096, *synthetic_store)
'''

CHECKPOINT = '''# Keep the verified archive private. The Files pane can transfer it when supported.
import tarfile

report = json.loads((DEST / 'training.json').read_text())
checkpoint = DEST / report['best_checkpoint']
run('-m', 'training.checkpoint_store', checkpoint)
export_root = Path('/kaggle/working') if Path('/kaggle/working').is_dir() else WORK
archive_path = export_root / f'{DEST.name}-{checkpoint.name}.tar.gz'
with tarfile.open(archive_path, 'w:gz') as archive:
    archive.add(DEST / 'training.json', 'training.json')
    archive.add(checkpoint, checkpoint.name)
with archive_path.open('rb') as artifact:
    archive_digest = hashlib.file_digest(artifact, 'sha256').hexdigest()
archive_path.with_suffix('.sha256').write_text(archive_digest + '\\n')
shutil.copyfile(DEST / 'training.json', export_root / f'{DEST.name}-training.json')
print(archive_path, 'SHA-256', archive_digest, report['epochs'])
'''


def build():
    intro = "# ISVD V3 research on a private free GPU runtime\n\nUse project-disjoint development calibration and validation. Checkpoints and corpus bytes belong in private storage.\n"
    bootstrap = BOOTSTRAP.replace("WORKSPACE", "'/tmp/isvd-v3' if Path('/kaggle/working').is_dir() else '/content/isvd-v3'")
    bootstrap = bootstrap.replace("'research-v2-runs'", "'research-v3-runs'")
    return {"cells": [{"cell_type": "markdown", "metadata": {}, "source": intro.splitlines(keepends=True)},
                      code(bootstrap), code(SETUP), code(SELECT), code(CHECKPOINT), code(SYNTHETIC)],
            "metadata": {"accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
                         "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
            "nbformat": 4, "nbformat_minor": 4}


if __name__ == "__main__":
    path = ROOT / "training/ISVD_GPU_Research_V3.ipynb"
    path.write_text(json.dumps(build(), indent=1) + "\n", encoding="utf-8", newline="\n")
