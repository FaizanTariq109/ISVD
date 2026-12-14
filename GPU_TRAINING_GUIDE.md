# ISVD GPU training guide

## FYP 1 V3 workflow

Open the [V3 notebook](training/ISVD_GPU_Research_V3.ipynb) in a private free CUDA session. It selects the correct workspace for Colab or Kaggle. Start with `expanded-weighted`, then use the same seed and calibration and validation folds for `baseline-weighted`. The expanded run changes both the negative support and the number of updates at a fixed epoch count. The separate profiles let you change focal loss, sampling, pooling, LoRA targets, context length or the fine-tuning regime independently. Each report records its parameters, accelerator, FP16 or BF16 mode, optimizer updates and token coverage. [V3 research report](MODEL_RESEARCH_V3_REPORT.md)

`PRIVATE_STORE` can point to an already accessible, private persistent directory. The trainer writes the epoch locally, verifies a SHA-256 manifest and atomically copies the epoch to the selected store. Use `python -m training.checkpoint_store <epoch-directory>` to verify recovery and add `--copy-to <private-destination>` to make a checked copy. Keep the matching `training.json` with the epoch and resume from the latest complete checkpoint. Colab runtime storage expires. The previous V2 runtime expired before a workstation copy was confirmed. Kaggle account phone verification currently blocks GPU and Internet.

`python -m training.research_v3_data` reproduces the expanded index on the reference workstation. It admits data from verified V2 development projects and reads only the Big-Vul commit column for exclusion. The sealed manifest and external benchmark remain untouched. Verify the generated development manifest against the published audit before training. [V3 dataset audit](reports/research-v3/dataset-audit.json)

For the synthetic study, acquire the pinned Juliet ZIP with `training.acquire_v2 juliet` and run `training.juliet_pairs --directory <public-data-directory> --examples <local-manifest>`. Run `training.juliet_pretrain` with that `--manifest`, the same public data `--directory`, and `--real-development-index configs/research-v3-development.json` for screening against the real development calibration and validation folds. Compare `--mode binary` and `--mode pairwise-cwe` on the same synthetic folds. The synthetic trainer evaluates only its synthetic validation fold. For a transfer study, supply a screened synthetic epoch to the real trainer using `--warm-start <epoch-directory>` and compare with a fresh-optimizer control. Keep both sources and weights out of Git.

`evaluation.research_v3_diagnostics` replays a saved real development checkpoint on CUDA, reports per-CWE recall and project bootstrap intervals, and profiles encoded single-function inference. It accepts a local audited pair manifest from `training.primevul_pair_audit --source <pinned-paired-train-jsonl>` for a separate before/fixed check using V3 validation anchors. This path reads only development data.

The stable hybrid detector runs locally at [127.0.0.1:8765](http://127.0.0.1:8765) independently of training. The GPU workflows download public, pinned inputs directly into a private session. Keep application history, submitted functions, raw derived indexes for the external test and credentials outside the notebook. Preserve the tested checkpoint while research models are evaluated. [Stable baseline and rollback](docs/STABLE_HYBRID_BASELINE.md)

## Launch the same workflow on either provider

1. Open the corresponding [Colab notebook](training/ISVD_GPU_Colab.ipynb) or [Kaggle notebook](training/ISVD_GPU_Kaggle.ipynb) as a private notebook in your account. Select a free CUDA GPU. For Colab, a Tesla T4 was verified. Kaggle’s editor requires phone verification for GPU and internet access on this account. [Colab availability and limits](https://research.google.com/colaboratory/faq.html) · [Kaggle notebook guide](https://www.kaggle.com/docs/notebooks)
2. Run the installation and corpus acquisition cells. They print the checked-out Git revision and verify every public shard. The development index must exist on the checked-out revision. It contains selected DiverseVul offsets for training and validation only. Verify the index commitment matches the local data audit. No Big-Vul labels or rows enter the trainer.
3. Run `PROFILE = 'smoke'` and check the CUDA device, optimizer update count and the new epoch checkpoint. For a fresh comparison, use the same source revision, development index, seed and data budgets. Switch to `PROFILE = 'scale'` after the smoke run passes. Compare UniXcoder with CodeBERT, and compare prefix windows against chunked inputs at lengths 256 and 512 within the available session. Start one run at a time. The `full` profile uses all 4,015 training and 4,934 validation rows.
4. Run the export cell and download the generated archive to the workstation before the free session expires. Keep it under `artifacts/research-v2` and out of Git. To resume, add `--resume` with the full saved epoch path and keep all configuration and data settings identical. The epoch directory includes the adapter or full model weights, optimizer, scaler and RNG state. Use a new output directory for an intentional protocol change. Treat `.pending` directories as incomplete.

The default path uses LoRA on query and value layers with gradient checkpointing, mixed precision, accumulation, validation-only threshold selection and early stopping. Supported GPUs with compute capability 8 or higher use native BF16 where available. The T4 uses FP16. Full fine-tuning is available through `--fine-tune full` for a measured memory budget. Source bytes stay in bounded training windows. The report counts original tokens, covered tokens, capped functions and windows by split and label. Window logits are pooled to one function-level prediction before loss and metrics.

## Reservation and reproduction

On the reference Windows host, acquire each corpus separately into the ignored `data/research-v2` folder. The script downloads ranges with verified sizes and full-file SHA-256. The reserve command uses the previously evaluated data only to exclude overlap. Keep `sealed-bigvul.json` and the raw corpora local.

~~~powershell
.venv/Scripts/python.exe -m training.acquire_v2 diversevul
.venv/Scripts/python.exe -m training.acquire_v2 bigvul
.venv/Scripts/python.exe -m training.acquire_v2 juliet
.venv/Scripts/python.exe -m training.research_v2_data reserve
.venv/Scripts/python.exe -m training.research_v2_data juliet
~~~

The `development-index.json` export contains public DiverseVul shard offsets and labels. Its commitment field binds it to the sealed test manifest without showing its rows. On the pinned inputs, match the export to `configs/research-v2-development.json` at SHA-256 `4119183e06e43a1989d40a392e0596f87dcba3d0053bb863681d6bb4a6ae6ddb`. Freeze model settings, calibration threshold, selected checkpoint hash and comparison policy using validation data before a final evaluation. The CodeBERT and UniXcoder checkpoint revisions and SHA-256 values are in `training/gpu_finetune_v2.py`. Audit final output against the SRS gate before any default-model change.

## Offline final evaluation

After choosing a candidate from validation, record the plan with `evaluation.research_v2_final freeze`. Supply `--training`, `--checkpoint` and `--plan` with the local training report, selected epoch directory and new evaluation plan path. Record the plan's digest before accessing the external cohort. Run `evaluation.research_v2_final evaluate` with the same arguments and a fresh `--output`, using `--device cuda` if local CUDA is available. The evaluator checks both digests, reuses the training tokenizer and windows, and reports checkpoint coverage, the frozen operating point, average precision, project-bootstrap intervals, annotated category recall and before/fixed pair consistency. Validation metrics and the local matched baseline comparison do not populate independent results.

For the development comparison, use `evaluation.research_v2_scores` with `--training`, `--checkpoint`, `--directory` and `--output` to export the frozen classifier's validation scores. Run `evaluation.research_v2` on the workstation to produce the baseline report and its local journal. Pass the journal and aligned scores to `evaluation.research_v2_fusion` with `--baseline-journal`, `--transformer-scores` and `--output`. Keep row-level outputs in the ignored research directory.

The executed Colab notebook has two checkpoint archives in its Files pane while the original runtime is available. Download `isvd-v2-full-development-checkpoint.tar.gz` and `isvd-v2-validation-checkpoints.tar.gz` directly to the ignored workstation artifact directory and check their hashes against the measured run. An expired runtime requires recreating the checkpoint with the pinned notebooks. [Private Colab notebook](https://colab.research.google.com/drive/1E2YHBdFp5dlhVmf-kkvQYv_-YibSIOVm) · [Observed archive digests](reports/research-v2/gpu-full-development.json)
