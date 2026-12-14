# ISVD GPU training guide

## FYP 1 V4 workflow

Kaggle phone verification is complete, and a private Tesla T4 batch completed both epochs of `length-matched-weighted`. Its initial output cell failed after training. The notebook export now uses the standard library, verifies the chosen epoch and writes the archive, SHA-256 sidecar and aggregate report to the private Kaggle output. The clone and public corpus stay in temporary runtime storage. Retry `382881881` is queued. Before downloading, confirm its version and successful status. Verify the local archive SHA-256 against the reported sidecar, then verify the extracted epoch using `python -m training.checkpoint_store <epoch-directory>`. Keep the archive and extracted epoch under ignored `artifacts/`. [Kaggle recovery run](https://www.kaggle.com/code/worldchef/isvd-gpu-research-v3/log?scriptVersionId=382881881) · [V4 research report](MODEL_RESEARCH_V4_REPORT.md)

The optional synthetic notebook cell defaults to Juliet V4 with the original C archived intact and `body_without_comments` as a diagnostic model input. Run the same frozen fold and seed under `binary`, `pairwise`, `contrastive` and `pairwise-cwe` for objective comparisons. A comparison with `function` measures the effect of removing header and comment cues. Synthetic scores remain separate from real paired validation and model promotion. [Shortcut audit](reports/research-v4/juliet-shortcuts.json)

To reproduce the expanded candidate audit and launch a future real paired comparison from the project root, use the local source files and an available CUDA environment.

```powershell
python -m training.research_v4_pairs --megavul data/research-v4/megavul --report reports/research-v4/real-pairs-audit.json
python -m training.juliet_pretrain --manifest data/research-v4/real-pairs.json --pair-audit reports/research-v4/real-pairs-audit.json --primevul-source data/research-v3/primevul-train-paired.jsonl --megavul-source data/research-v4/megavul --real-development-index configs/research-v3-development.json --mode binary --output artifacts/research-v4/paired-binary
```

Change only `--mode` and `--output` for the other objectives. The runner validates the audit digest and source hashes, uses the distinct paired calibration fold and reports exact support. The current audit has 161 training, 23 calibration and 21 validation pairs. `python -m evaluation.research_v4_pair_baselines --output reports/research-v4/pair-baselines.json` provides a local frozen-detector comparison. Keep development source snapshots, the offset manifest and model artifacts out of Git and public notebook outputs. [Pair admission audit](reports/research-v4/real-pairs-audit.json)

## Historical V3 workflow

Open the [V3 notebook](training/ISVD_GPU_Research_V3.ipynb) in a private free CUDA session. It selects the workspace for Colab or Kaggle. Run the first two code cells, then run `length-matched-weighted` in the training cell. The notebook builds its index from the published development offsets and verifies its SHA-256. Compare against the completed `baseline-weighted` with the same seed, schedule and calibration and validation folds. The expanded run changes both the negative support and the number of updates at a fixed epoch count. Additional profiles change focal loss, sampling, pooling, LoRA targets, context length or the fine-tuning regime. Set `REF` to the exact replay commit before cloning. Each report records its parameters, accelerator, FP16 or BF16 mode, optimizer updates and token coverage. [V3 research report](MODEL_RESEARCH_V3_REPORT.md)

`python -m training.research_v3_data` reproduces the expanded index on the reference workstation. It admits data from verified V2 development projects and reads only the Big-Vul commit column for exclusion. The sealed manifest and external benchmark remain untouched. Verify the generated development manifest against the published audit before training. [V3 dataset audit](reports/research-v3/dataset-audit.json)

To reproduce a historical synthetic protocol, choose `juliet-1.3-c-statement-pairs-v1` or `juliet-1.3-c-statement-pairs-v2` with `training.juliet_pairs --protocol`. Use `training.juliet_pretrain --manifest <local-manifest> --real-development-index configs/research-v3-development.json` to apply real development clone screening before transfer. Set `WARM_START` to the screened epoch in the notebook's real cell, select `baseline-weighted` and give the run a distinct `RUN_NAME`. Use the same seed and a fresh optimizer for the matched cold comparison. Keep both sources and weights out of Git.

If a private persistence root is already accessible, set `PRIVATE_STORE` before training. The trainer mirrors each epoch atomically after checking its SHA-256 manifest. The notebook verifies saved epochs on restoration and the trainer requires matching resume settings and development digest. Use `python -m training.checkpoint_store <epoch-directory>` to verify a recovery, or add `--copy-to <private-destination>` to make a checked copy. Keep `training.json` with the epoch. Export the chosen epoch and record the printed archive SHA-256. A path in `/content` or `/kaggle/working` alone is runtime-scoped. Confirm a durable copy before relying on the checkpoint after disconnection. [Checkpoint status](MODEL_RESEARCH_V3_REPORT.md#checkpoint-status-and-live-application)

`evaluation.research_v3_diagnostics` replays a saved real development checkpoint on CUDA, reports per-CWE recall and project bootstrap intervals, and profiles encoded single-function inference. It accepts a local audited pair manifest from `training.primevul_pair_audit --source <pinned-paired-train-jsonl>` for a separate before/fixed check using V3 validation anchors. This path reads only development data.

With the local GGNN weights and analyzers available, run `python -m evaluation.research_v3_pair_baselines --output reports/research-v3/pair-baselines.json` against the same anchored pair manifest. The command publishes aggregate paired order, threshold success and coverage. The selected code stays local.

The stable hybrid detector runs locally at [127.0.0.1:8765](http://127.0.0.1:8765) independently of training. The GPU workflows download public, pinned inputs directly into a private session. Keep application history, submitted functions, raw derived indexes for the external test and credentials outside the notebook. Preserve the tested checkpoint while research models are evaluated. [Stable baseline and rollback](docs/STABLE_HYBRID_BASELINE.md)

## Launch the same workflow on either provider

1. Open the corresponding [Colab notebook](training/ISVD_GPU_Colab.ipynb) or [Kaggle notebook](training/ISVD_GPU_Kaggle.ipynb) as a private notebook in your account. Select a free CUDA GPU. A Tesla T4 has been verified on both services. [Colab availability and limits](https://research.google.com/colaboratory/faq.html) · [Kaggle notebook guide](https://www.kaggle.com/docs/notebooks)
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
