# Held-out evaluation

The original Devign evidence below is preserved. The follow-up used validation-only model selection and a separate, project-filtered PrimeVul C cohort. [Model experiments](MODEL_EXPERIMENTS.md) · [Dataset audit](../docs/DATASET_AUDIT.md)

## Frozen GGNN on held-out Devign

13 December 2026. The native Windows CPU run processed 22,149 audited functions from the 27,318-row distribution. Joern produced 22,046 usable graphs with 103 unsupported functions and zero failed batches.

| Partition | Supported graphs | Vulnerable label | Other label |
| --- | ---: | ---: | ---: |
| Train | 16,035 | 7,032 | 9,003 |
| Validation | 2,888 | 1,334 | 1,554 |
| Held-out test | 3,123 | 1,366 | 1,757 |

Training stopped after seven epochs and selected epoch 3 using validation F1 under an FPR cap of 0.25. Its validation F1 was 0.4026 and validation FPR was 0.2420. The selected threshold of 0.53 remained fixed for test evaluation. The test partition contains 1,202 FFmpeg functions and 1,921 QEMU functions.

| Held-out metric | GGNN | Static API baseline | Majority baseline |
| --- | ---: | ---: | ---: |
| Accuracy | 0.5479 | 0.5616 | 0.5626 |
| Precision | 0.4734 | 0.4000 | 0.0000 |
| Recall | 0.2994 | 0.0044 | 0.0000 |
| F1 | 0.3668 | 0.0087 | 0.0000 |
| False-positive rate | 0.2590 | 0.0051 | 0.0000 |
| False-negative rate | 0.7006 | 0.9956 | 1.0000 |
| ROC-AUC | 0.5546 | 0.4996 | 0.5000 |
| Average precision | 0.4750 | 0.4372 | 0.4374 |
| True negative | 1,302 | 1,748 | 1,757 |
| False positive | 455 | 9 | 0 |
| False negative | 957 | 1,360 | 1,366 |
| True positive | 409 | 6 | 0 |

The GGNN exceeded both baselines on F1 and recall and had lower accuracy than either. The static baseline only detects direct calls to a small fixed list of unbounded APIs, so its recall is limited by design. The GGNN missed the provisional F1 ≥ 0.70 and FPR ≤ 0.25 goals. Scores are uncalibrated. Both projects appear in each split. Labels, syntax exclusions, missing project context and imperfect clone coverage limit generalization.

CPU inference from an already extracted graph took a median of 3.27 ms and a p95 of 7.66 ms over 100 warm samples. Graph extraction plus classification took a median of 1.78 s and a p95 of 1.93 s over 20 supported functions, after a separate warm-up. Local explanation quality is measured separately.

The evaluated model is ggnn-4ef74e331928. SHA-256 4ef74e33192862407d8c628d546713299738727a96bd80cfebc63e59e1f08705. See the [metrics JSON](evaluation/metrics.json), [confusion matrices](evaluation/confusion.png), [ROC and precision–recall curves](evaluation/curves.png), [learning curves](evaluation/learning.png) and [validation-only pilots](../PROGRESS.md).

The 4,096-function experiment remains under [validation metrics](evaluation-4096-validation/metrics.json). Its checkpoint was selected by validation loss. The final run used the validation operating-point policy documented in DECISIONS.md.

## Explanation review

The local Phi-3 Mini component returned valid source excerpts and prose guidance for all three synthetic checks. The source-comment instruction marker was absent in the generated output. The tests used fixture scores so they did not measure classifier quality. The actual held-out browser example also yielded a grounded quote and verified copyable guidance after context bounding. Its summary was broader than the quoted write and is a review hypothesis. Matching evidence only verifies the excerpt and its location. Results remain private in reports/evaluation/explanations.json and reports/screenshots/live.

The bounded-profile latency run completed all 20 held-out functions flagged by the model. Eighteen returned grounded guidance. The other two hit the local explanation deadline and kept their predictions. Scan latency from job submission to saved result had a median of 38.38 s and p95 of 54.10 s. For the 18 scans with guidance, median latency was 37.22 s and p95 was 51.66 s. The bounded profile includes periodic model unloading, so some scans include a model reload.

The original exporter used one field for explanation status and duration, which made its availability counts incorrect. The corrected local report, reports/evaluation/latency-flagged-corrected.json, restores the statuses from the saved log after matching all 20 entries against their stage durations and fallback reasons. It preserves the original timing measurements. The earlier latency run lacked per-scan status in its log, so its availability count is unknown.
