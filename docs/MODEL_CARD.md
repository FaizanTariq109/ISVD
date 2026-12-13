# ISVD model card

The neural checkpoint and feature input below are unchanged. The application now displays a separate hybrid verdict based on native findings, potential contracts and the frozen neural threshold. New independent comparisons found a modest increase in false positives and no additional held-out positives for the hybrid. The hybrid measures a decision policy, while this card describes trained weights. [Hybrid detection evidence](../HYBRID_DETECTION_REPORT.md)

| Field | Active development checkpoint | Experimental compact checkpoint |
| --- | --- | --- |
| Version | `ggnn-4ef74e331928` | `ggnn-c9fad8d4f95d` |
| Weight SHA-256 | `4ef74e33192862407d8c628d546713299738727a96bd80cfebc63e59e1f08705` | `c9fad8d4f95df338cfb89890da511eb97ea8418a187d4a3b7a76c041cb2c2e2f` |
| Local location | `artifacts/current`, preserved original under `artifacts/full` | `artifacts/research/full-compact` |
| Architecture | Relational GGNN with mean/max pooling | Compact relational GGNN with mean/max pooling and higher training dropout |
| Graph format | `joern-4.0.707-ast-cfg-v1` | `joern-4.0.707-ast-cfg-v1` |
| Feature format | `isvd-node-kind-token-v1` | `isvd-node-kind-token-v1` |
| Classification threshold | 0.53 | 0.59 |
| Training support | 16,035 functions | 16,035 functions |
| Devign validation F1 / FPR | 0.4026 / 0.2420 | 0.4275 / 0.2400 |
| Original Devign test F1 / FPR | 0.3668 / 0.2590 | No new evaluation on the consumed split |
| Independent C subset F1 / FPR | 0.0545 / 0.1236 | 0.0674 / 0.1534 |

ISVD accepts one supported C function and optional headers or declarations, up to 64 KiB in UTF-8. It parses code locally and returns an uncalibrated model score and a thresholded label. It is intended for teaching and supplemental manual review. Automated release gates, severity assignment, exploitability decisions and claims that software is safe are outside its evaluated uses.

The supported training data comes from two projects, FFmpeg and QEMU. The function-only input omits callers, linked definitions and build state and masks preprocessing directives. Graph features compress identifiers and locations and contain no whole-program flow. Label noise, unsupported functions, unresolved context and changing code distributions can affect results. Independent evidence contains only 31 positives out of 1,511 functions. [Dataset audit](DATASET_AUDIT.md) · [Experiment findings](../reports/MODEL_EXPERIMENTS.md)

Phi-3 Mini offers independent review hypotheses after a flagged classification. The service checks that referenced excerpts occur in the supplied source. It does not validate the proposed remediation's correctness. A reviewer should confirm capacity, null behavior, error handling and caller assumptions before applying guidance. Failed, stopped and timed-out guidance leave the saved prediction available.

Store trained artifacts locally. The service checks safetensors metadata, graph schema and SHA-256 at startup. Use the pinned [training instructions](TRAINING.md) to generate weights on another suitable host. Formal release quality remains below the provisional SRS threshold.
