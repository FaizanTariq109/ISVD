"""Generate the private Colab or Kaggle V3 research notebook."""

import json

from training.build_gpu_notebooks import BOOTSTRAP, code
from training.data import ROOT

SELECT = '''# One experiment per run. Use the same seed, windows and validation/calibration folds.
INDEX = REPO / 'configs/research-v3-development.json'
run('-m', 'training.acquire_v2', 'diversevul', '--out', DATA)
assert INDEX.is_file()
PROFILE = 'expanded-weighted'
PROFILES = {
    'baseline-weighted': ['--train-cohort', 'baseline_train', '--objective', 'weighted'],
    'expanded-weighted': ['--objective', 'weighted'],
    'expanded-focal': ['--objective', 'focal'],
    'expanded-balanced': ['--objective', 'ce', '--sampling', 'balanced'],
    'expanded-max-margin': ['--objective', 'weighted', '--pooling', 'max-margin'],
    'expanded-broad-lora': ['--objective', 'weighted', '--lora-layers', 'attention-mlp', '--lora-rank', '16'],
    'expanded-512': ['--objective', 'weighted', '--context', '512'],
    'expanded-full-finetune': ['--objective', 'weighted', '--fine-tune', 'full', '--lr', '0.00002'],
}
EPOCHS = 2
PRIVATE_STORE = None  # Set to an existing private directory accessible from this runtime.
DEST = OUTPUT / PROFILE
if PRIVATE_STORE is not None:
    assert Path(PRIVATE_STORE).is_dir(), 'The selected private storage root must already exist.'
store = ['--checkpoint-store', str(Path(PRIVATE_STORE) / PROFILE)] if PRIVATE_STORE else []
checkpoints = sorted(DEST.glob('epoch-*/checkpoint-sha256.json'))
resume = ['--resume', str(checkpoints[-1].parent)] if checkpoints else []
run('-m', 'training.gpu_finetune_v2', '--directory', DATA, '--index', INDEX,
    '--output', DEST, '--encoder', 'unixcoder', '--context', 256, '--max-windows', 6,
    '--batch-size', 8, '--accumulation', 2, '--epochs', EPOCHS, *PROFILES[PROFILE], *store, *resume)
'''

CHECKPOINT = '''# Keep the verified archive private. The Files pane can transfer it when supported.
import tarfile

report = json.loads((DEST / 'training.json').read_text())
checkpoint = DEST / report['best_checkpoint']
run('-m', 'training.checkpoint_store', checkpoint)
archive_path = WORK / f'{DEST.name}-{checkpoint.name}.tar.gz'
with tarfile.open(archive_path, 'w:gz') as archive:
    archive.add(DEST / 'training.json', 'training.json')
    archive.add(checkpoint, checkpoint.name)
print(archive_path, report['epochs'])
'''


def build():
    intro = "# ISVD V3 research on a private free GPU runtime\n\nUse project-disjoint development calibration and validation. Checkpoints and corpus bytes belong in private storage.\n"
    bootstrap = BOOTSTRAP.replace("WORKSPACE", "'/kaggle/working/isvd-v3' if Path('/kaggle/working').is_dir() else '/content/isvd-v3'")
    return {"cells": [{"cell_type": "markdown", "metadata": {}, "source": intro.splitlines(keepends=True)},
                      code(bootstrap), code(SELECT), code(CHECKPOINT)],
            "metadata": {"accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
                         "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
            "nbformat": 4, "nbformat_minor": 4}


if __name__ == "__main__":
    path = ROOT / "training/ISVD_GPU_Research_V3.ipynb"
    path.write_text(json.dumps(build(), indent=1) + "\n", encoding="utf-8", newline="\n")
