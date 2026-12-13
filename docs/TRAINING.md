# Devign data and GGNN training

## Reaching-definition representation study

After creating the audited split and baseline graph selection, build the current Joern bridge with `scripts/setup.ps1 -Development` on Windows or `bash scripts/setup.sh` on Linux. Run `python -m evaluation.dependency_probe --output reports/hybrid/dependency-probe.json` in the installed environment. It caches a new layered graph selection, fits both tested representations on the same training functions and chooses cutoffs on the same validation set. Neither of the final PrimeVul strata participates. `--train-count` and `--validation-count` bound the experiment.

The larger GGNN ablation uses a matched export from the same data. Both weights remain in the ignored artifact directory. Use `--dependencies` for a GGNN checkpoint trained with auxiliary relations. Its training selection and inference graphs both require the declared dependency layer.

~~~powershell
.venv/Scripts/python.exe -m evaluation.dependency_probe --train-count 1024 --validation-count 256 --export-selection data/dependency-ggnn-selection.json --output reports/hybrid/dependency-motifs-larger.json
.venv/Scripts/python.exe -m training.experiments --config configs/dependency-ablation.json --output artifacts/hybrid/dependency-ablation
~~~

For an authenticated free Colab runtime, open [ISVD_Training.ipynb](../training/ISVD_Training.ipynb) and run setup through the audited graph selection. The notebook checks out `development`. Set `RUN_DEPENDENCY_PROBE = True` and run the optional comparison cell. It uses the notebook’s active environment and selection paths. The probe is CPU-compatible. For the separate GGNN fit, set `USE_CUDA = True` if the notebook verifies available CUDA. Copy approved aggregates and your private checkpoint back to the workspace. Authentication and free accelerator quota have not been verified. A C-aware frozen encoder such as Microsoft UniXcoder-base-nine remains an experiment candidate. [Colab usage limits](https://research.google.com/colaboratory/faq.html) · [Microsoft UniXcoder](https://github.com/microsoft/CodeBERT/tree/master/UniXcoder)

Use the 27,318-function FFmpeg and QEMU Devign distribution from CodeXGLUE. The dataset fields are id, func, target, project and commit_id. Target true marks a function labeled vulnerable by the dataset. The paper used four projects in its original experiments. This public distribution covers two. The dataset card identifies the Computational Use of Data Agreement. Source files come from upstream open-source projects with their own notices. Download locally and keep raw data, graphs, encoded records and model weights outside Git and public deployment packages. [Devign paper](https://proceedings.neurips.cc/paper/2019/hash/49265d2447bc3bbfe9e76306ce40a31f-Abstract.html) · [Research dataset notes](https://sites.google.com/view/devign/home) · [CodeXGLUE task](https://github.com/microsoft/CodeXGLUE/tree/main/Code-Code/Defect-detection) · [Pinned distribution](https://huggingface.co/datasets/google/code_x_glue_cc_defect_detection/tree/69bd48c03223c2104342acd9a807caf61ac3efb8) · [C-UDA terms](https://spdx.org/licenses/C-UDA-1.0.html)

| Input | SHA-256 |
| --- | --- |
| train.parquet | e319c83e2e816a10aeeebe78668aa95b757b04e555700bf5f826766b0e80bb06 |
| validation.parquet | a17a76ed040d7f8657d1ff741f967b44704c008101ac958e2990ad468203cfa4 |
| test.parquet | 259c944eb4f8689e83895de476a00fe4cadf4839636769e725d3744fc36cfcd5 |

Input file names identify the publisher's shards. The audit recombines them, validates function scope and C syntax, removes exact duplicate rows and discards exact duplicates with conflicting labels. It joins project and commit groups, normalized signatures and candidate near duplicates into connected components. The near-duplicate search uses five-token shingles and verifies candidate Jaccard similarity at or above 0.88. Capped buckets bound processing and can miss clones. StratifiedGroupKFold keeps connected components together and balances project and target strata with seed 2026. Both projects appear in each split, so the held-out test estimates within-distribution generalization.

## Reproduce

Use terminal from the project root after development setup. On Linux or WSL2 replace the Python executable with .venv/bin/python.

~~~powershell
.\.venv\Scripts\python.exe -m training.data download
.\.venv\Scripts\python.exe -m training.data audit
.\.venv\Scripts\python.exe -m training.data graphs
.\.venv\Scripts\python.exe -m training.train --output artifacts/full --epochs 14 --patience 4 --batch-size 32 --threads 6
.\.venv\Scripts\python.exe -m evaluation.run --checkpoint artifacts/full
~~~

For the original graph and training pilot, use training.data graphs --limit 256 --output data/joern-pilot.json and training.train --selection data/joern-pilot.json --output artifacts/pilot --epochs 6 --patience 3 --hidden 32 --batch-size 16 --selection-metric loss. During model selection, use the validation partition only. Set --partition validation if running the evaluation CLI early.

Graph exports are cached by graph schema and split hash. Re-run the same extraction command to keep completed graph work and retry failed batches. Successful individual outputs and unsupported graph exclusions are recorded separately. Review class and project counts in data/split.json and the corresponding selection report before interpreting results. Resume interrupted training in the same directory with the same arguments and --resume. Longer schedules may raise --epochs, but early stopping still applies. Each epoch writes its state atomically. Keep the training-state.pt file from your own run.

To activate weights, set ISVD_CHECKPOINT to the directory containing model.json and model.safetensors before launch, or place that pair under artifacts/current. The app verifies the weight SHA-256, schema and metadata. The training state is for resume. A local trained artifact can be copied between trusted workspace checkouts without the corpus or the optimizer state.

## Validation grid and independent evaluation

Reuse the full graph cache created above. The pilot command chooses the same deterministic 4,096 Devign selection used for this grid. The experiment launcher runs the committed variants and refits the validation winner on `data/selection.json` with four CPU threads. It caches complete trials and resumes an interrupted epoch checkpoint from the existing output directory. Use a new `--output` directory when changing the grid.

~~~powershell
.venv/Scripts/python.exe -m training.data graphs --limit 4096 --output data/joern-4096.json
.venv/Scripts/python.exe -m training.experiments --full
.venv/Scripts/python.exe -m evaluation.validation --linear --checkpoint artifacts/full --checkpoint artifacts/research/full-compact --output reports/model-research/reproduced-validation.json
New-Item -ItemType Directory -Force data/primevul
$test = 'https://huggingface.co/datasets/colin/PrimeVul/resolve/4fd7158322872d711e90f091dbd8673ef32cb1be/primevul_test.jsonl'
curl.exe --fail --location $test --output data/primevul/test.jsonl
.venv/Scripts/python.exe -m evaluation.independent prepare
.venv/Scripts/python.exe -m evaluation.independent evaluate --checkpoint artifacts/full --output reports/model-research/reproduced-baseline.json
.venv/Scripts/python.exe -m evaluation.independent evaluate --checkpoint artifacts/research/full-compact --output reports/model-research/reproduced-candidate.json
~~~

Freeze the checkpoint and operating threshold before using the independent evaluator. Leave its published aggregate results out of subsequent selection. The explicit digest check, filters, sample support and caveats are recorded in the [dataset audit](DATASET_AUDIT.md).

### Optional frozen encoder probe

The CodeBERT probe takes an official local Microsoft checkpoint and checks its weight digest before restricted weight loading. It runs offline once its optional dependency and checkpoint are present. Use the pinned revision below and leave the approximately 499 MB weight file outside Git. Downloads that time out can resume with `curl.exe --continue-at -`.

~~~powershell
.venv/Scripts/python.exe -m pip install --target .tools/codebert-deps transformers==4.57.6
New-Item -ItemType Directory -Force .tools/codebert-base
$base = 'https://huggingface.co/microsoft/codebert-base/resolve/3b0952feddeffad0063f274080e3c23d75e7eb39'
foreach ($name in @('config.json','merges.txt','vocab.json','tokenizer_config.json','special_tokens_map.json','pytorch_model.bin')) {
    curl.exe --fail --location "$base/$name" --output ".tools/codebert-base/$name"
    if ($LASTEXITCODE) { throw "Download failed for $name" }
}
.venv/Scripts/python.exe -c "import runpy, sys; sys.path.append('.tools/codebert-deps'); runpy.run_module('evaluation.codebert_probe', run_name='__main__')" --weights .tools/codebert-base --output reports/model-research/reproduced-codebert.json
~~~

For the C-aware comparison, use the same dependency directory and download the listed files from the pinned [UniXcoder-base-nine revision](https://huggingface.co/microsoft/unixcoder-base-nine/tree/5f0dc256eb0904af496d427451da5d7f90261676) into `.tools/unixcoder-base-nine`. The checkpoint is about 504 MB and its expected SHA-256 is `e28385bb916434983692dfdd57f5c78c64f92d4a26614965d1e9d150b4a37145`. The probe selects the same 384 training and 192 validation functions as the CodeBERT run, and `--with-graph` compares hashed AST/CFG motifs and a combined feature vector on those same functions.

~~~powershell
New-Item -ItemType Directory -Force .tools/unixcoder-base-nine
$base = 'https://huggingface.co/microsoft/unixcoder-base-nine/resolve/5f0dc256eb0904af496d427451da5d7f90261676'
foreach ($name in @('config.json','merges.txt','vocab.json','tokenizer_config.json','special_tokens_map.json','pytorch_model.bin')) {
    curl.exe --fail --location --continue-at - "$base/$name" --output ".tools/unixcoder-base-nine/$name"
    if ($LASTEXITCODE) { throw "Download failed for $name" }
}
.venv/Scripts/python.exe -c "import runpy, sys; sys.path.append('.tools/codebert-deps'); runpy.run_module('evaluation.codebert_probe', run_name='__main__')" --encoder unixcoder-nine --with-graph --weights .tools/unixcoder-base-nine --output reports/hybrid/unixcoder-graph-probe.json
~~~

## Cloud workflow

Use [ISVD_Training.ipynb](../training/ISVD_Training.ipynb) for Colab or a compatible Linux notebook runtime. It checks out the development branch or uses an existing uploaded workspace, installs the pinned project tools, reproduces the split, runs Joern, and writes a resumable checkpoint before optional evaluation. An accelerator runtime has quota and session limits. Preserve your checkpoint directory between sessions if authorized to use your chosen storage. No cloud workflow is needed for local submission or scanning. [Colab usage limits](https://research.google.com/colaboratory/faq.html)
