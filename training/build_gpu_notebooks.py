"""Build the paired Kaggle and Colab research notebooks from the same cells."""

import json

from training.data import ROOT


BOOTSTRAP = '''import json
import subprocess
import sys
from pathlib import Path
import torch

# Use a GPU runtime from the provider's free tier.
assert torch.cuda.is_available(), 'Select an available free CUDA runtime first.'
print(torch.cuda.get_device_name(), torch.__version__)
WORK = Path(WORKSPACE)
REPO = WORK / 'isvd'
REPO_URL = 'https://github.com/FaizanTariq109/ISVD.git'
REF = 'development'  # Replace it with the recorded commit for exact replay.
DATA = WORK / 'public-research-data'
OUTPUT = WORK / 'research-v2-runs'
WORK.mkdir(parents=True, exist_ok=True)
if not REPO.exists():
    subprocess.run(['git', 'clone', '--branch', 'development', REPO_URL, str(REPO)], check=True)
    if REF != 'development':
        subprocess.run(['git', 'checkout', '--detach', REF], check=True, cwd=REPO)
rev = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=REPO, text=True).strip()
print('ISVD source revision:', rev)
if REF != 'development':
    expected = subprocess.check_output(['git', 'rev-parse', REF], cwd=REPO, text=True).strip()
    assert expected == rev, 'Existing checkout differs from the requested revision.'

def run(*command):
    subprocess.run([sys.executable, *map(str, command)], check=True, cwd=REPO)

run('-m', 'pip', 'install', '-q', 'transformers==4.57.6', 'peft==0.18.0',
    'tree-sitter==0.25.2', 'tree-sitter-c==0.24.1', 'safetensors>=0.6.2',
    'pyarrow>=17', 'scikit-learn>=1.5', 'scipy>=1.14')
run('-m', 'pip', 'install', '-q', '--no-deps', '-e', REPO)
'''

DATA = '''# The public offset index has train and validation rows only.
INDEX = REPO / 'configs/research-v2-development.json'
assert INDEX.is_file(), 'Finish the local independent reservation and push its development index first.'
run('-m', 'training.acquire_v2', 'diversevul', '--out', DATA)
print('Development manifest:', INDEX.name)
'''

TRAIN = '''PROFILE = 'smoke'  # Use 'scale' for matched comparisons and 'full' for the whole development split.
ENCODER = 'unixcoder'  # Alternative: 'codebert'
CONTEXT = 256        # Alternative: 512
WINDOW_POLICY = 'chunks'  # Alternative: 'prefix'
if PROFILE == 'smoke':
    limits = ['--train-limit', '128', '--validation-limit', '192', '--epochs', '1']
elif PROFILE == 'scale':
    limits = ['--train-limit', '2048', '--validation-limit', '1024', '--epochs', '2']
elif PROFILE == 'full':
    limits = ['--epochs', '2']
else:
    raise ValueError('Unknown training profile.')
DEST = OUTPUT / f'{PROFILE}-{ENCODER}-{CONTEXT}-{WINDOW_POLICY}'
resume = []  # Example: ['--resume', str(DEST / 'epoch-001')]
run('-m', 'training.gpu_finetune_v2', '--directory', DATA, '--index', INDEX,
    '--output', DEST, '--encoder', ENCODER, '--context', CONTEXT,
    '--window-policy', WINDOW_POLICY, '--max-windows', '6', '--batch-size', '2',
    '--accumulation', '8', '--fine-tune', 'lora', '--seed', '2026', *limits, *resume)
'''

REPORT = '''report = json.loads((DEST / 'training.json').read_text())
best = next(row for row in report['epochs'] if row['checkpoint'] == report['best_checkpoint'])
print(json.dumps({'revision': rev, 'gpu': report['gpu'], 'precision': report['precision'],
                  'best': best, 'coverage': report['coverage'],
                  'gpu_peak_allocated_mib': report['gpu_peak_allocated_mib']}, indent=2))
'''

EXPORT = '''# Archive the chosen checkpoint in private session storage for local download.
import tarfile

checkpoint = DEST / report['best_checkpoint']
archive_path = OUTPUT / f'{DEST.name}-checkpoint.tar.gz'
with tarfile.open(archive_path, 'w:gz') as archive:
    archive.add(DEST / 'training.json', 'training.json')
    archive.add(checkpoint, checkpoint.name)
print(archive_path)
'''


def code(text):
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
            "source": text.splitlines(keepends=True)}


def build(provider, work):
    intro = (f"# ISVD research V2 on {provider}\n"
             "Use a private notebook and a free GPU. Fetch the pinned public corpus directly. "
             "Keep local application data, evaluation rows and credentials out of the notebook. "
             "This notebook measures training and validation. The independent evaluation stays local and sealed.\n")
    return {"cells": [{"cell_type": "markdown", "metadata": {}, "source": intro.splitlines(keepends=True)},
                      code(BOOTSTRAP.replace("WORKSPACE", repr(work))), code(DATA), code(TRAIN), code(REPORT), code(EXPORT)],
            "metadata": {"accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
                         "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
            "nbformat": 4, "nbformat_minor": 4}


if __name__ == "__main__":
    for provider, work in (("Kaggle", "/kaggle/working/isvd-research-v2"), ("Colab", "/content/isvd-research-v2")):
        path = ROOT / "training" / f"ISVD_GPU_{provider}.ipynb"
        path.write_text(json.dumps(build(provider, work), indent=1) + "\n", encoding="utf-8")
