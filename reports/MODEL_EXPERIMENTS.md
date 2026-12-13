# GGNN model investigation

The compact GGNN improved Devign validation F1 by 0.0248 with similar FPR. On the independent C subset its F1 rose from 0.0545 to 0.0674, along with a higher false-positive rate and lower ROC-AUC. The active local checkpoint remains the accepted baseline. The candidate is preserved for opt-in evaluation. Neither checkpoint meets the provisional F1 target of 0.70.

## Protocol and representation

Reused the audited Devign group split and the same Joern graph artifacts for each run. The seed was 2026, batch size 32, with four CPU threads. The 4,096-record pilot selection provided 2,964 train and 534 validation graphs. The pilot ran up to seven epochs with patience three. The grid winner was refit on 16,035 train and 2,888 validation graphs for up to 14 epochs with patience four. Both checkpoints and cutoffs were selected before scoring their independent evaluation. Validation selection maximized F1 subject to FPR ≤ 0.25 on a 0.01 threshold grid. The original Devign test remains historical evidence.

The Joern export keeps AST and CFG edges. The graph encoder adds reverse directions, uses normalized node kind, call names, operators and coarse literals, and fits vocabularies from training graphs. An edge-specific linear transform accumulates directed messages. GRU updates retain a node state. Mean/max pooling reduces the states to a function-level vector in the baseline. This loses ordering unless edges or features capture it. V2 tests attention/max pooling, numeric line position and degree, hashed node and edge motifs, and optional source-order links. Source-order links connect one deterministic anchor per adjacent source line. They contain no reaching-definitions semantics. Def-use and control dependence overlays are plausible next inputs, but require validation of graph coverage, alignment and workspace resource use before they can be compared. Functions whose security depends on external declarations, macros or callers remain outside full semantic visibility.

## Devign pilot validation

| Configuration | F1 | FPR | ROC-AUC | Epoch selected | Fit seconds | Sampled epoch peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Reference | 0.3438 | 0.2474 | 0.4967 | 1 | 37.84 | 873.7 |
| Compact | 0.4296 | 0.2474 | 0.5406 | 7 | 35.07 | 797.9 |
| Attention plus focal objective | 0.2793 | 0.2125 | 0.5249 | 7 | 98.12 | 921.9 |
| Structural context | 0.3551 | 0.2369 | 0.5332 | 4 | 43.65 | 852.7 |
| Structural context and source order | 0.3343 | 0.1812 | 0.5059 | 1 | 40.44 | 874.0 |

The compact variant uses 32 hidden units, two propagation steps, 0.35 dropout, a 0.0015 learning rate and balanced BCE. The richer variants experiment with up to four steps, attention, focal loss, class weighting, learning-rate decay and contextual features. Several knobs move together in this small grid, so it ranks configurations without estimating the individual effect of any one knob. Exact flags, digests and configurations are in the [grid configuration](../configs/model-experiments.json) and [pilot results](model-research/pilot-grid.json).

## Devign full validation and error slices

| Model | Threshold | F1 | Recall | FPR | ROC-AUC | Average precision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Frozen baseline | 0.53 | 0.4026 | 0.3231 | 0.2420 | 0.5605 | 0.5108 |
| Compact GGNN | 0.59 | 0.4275 | 0.3478 | 0.2400 | 0.5642 | 0.5268 |
| Hashed graph motifs with balanced logistic regression | 0.57 | 0.3953 | 0.3141 | 0.2362 | 0.5614 | 0.5146 |

The fast alternative uses 65,536 hash bins, log-count features and L2 feature normalization. It completed fitting, validation and error slicing in 52.48 seconds at 2,116.6 MiB sampled RSS. The compact GGNN fit took 414.49 summed epoch seconds at 2,506.9 MiB maximum sampled epoch RSS. It selected epoch 10. In the compact run, training loss fell from 0.7749 to 0.5639 while validation loss rose from 0.7853 to 0.9149. Thresholded validation F1 peaked before the last epoch. This divergence indicates overfitting under this setup and shows why selecting solely by training loss would give misleading results. [Training curve and configuration](model-research/compact-training.json)

![Full compact GGNN learning and operating-point curves](model-research/compact-learning.png)

| Devign validation slice | Support | Baseline recall / FPR | Compact recall / FPR |
| --- | ---: | ---: | ---: |
| FFmpeg | 1,169 | 0.5131 / 0.4168 | 0.3852 / 0.2952 |
| QEMU | 1,719 | 0.1630 / 0.1437 | 0.3163 / 0.2090 |
| Fewer than 32 nodes | 338 | 0.0863 / 0.0302 | 0.3381 / 0.1658 |
| 32–127 nodes | 1,099 | 0.1968 / 0.1426 | 0.3738 / 0.2248 |
| At least 128 nodes | 1,451 | 0.4624 / 0.3755 | 0.3309 / 0.2714 |

Compact catches more positives among QEMU and smaller graphs while triggering more false alarms in those slices. It reduces false alarms in FFmpeg and the largest graphs and also misses more positives in those slices. These associations give concrete follow-up test cases. They do not establish that graph size or project causes a particular error. Validation slices include aggregate true and false positive and negative counts. [Baseline and linear diagnostic](model-research/validation-baseline-and-linear.json) · [Compact diagnostic](model-research/validation-candidate.json)

## Independent evaluation with frozen weights

Both models scored the same 1,511 graphs using their fixed cutoffs. The cohort has 31 positives. The selected model did not change after independent scoring. The compact model remains the validation-selected candidate, and the release gate remains open.

| Checkpoint | F1 | Recall | FPR | ROC-AUC | Average precision | TP / FP / FN / TN |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Frozen baseline | 0.0545 | 0.1935 | 0.1236 | 0.7006 | 0.0408 | 6 / 183 / 25 / 1,297 |
| Compact candidate | 0.0674 | 0.2903 | 0.1534 | 0.6444 | 0.0320 | 9 / 227 / 22 / 1,253 |

The candidate found three additional positives at the cost of 44 additional false positives. Its precision was 0.0381, with about 25 false alarms per true positive for the measured cohort. The higher F1 at one threshold does not carry into average precision or ROC-AUC. Severe class imbalance, target noise and cross-project distribution shift limit transfer. The independent cohort is now consumed for these two frozen runs. Further tuning requires a new untouched gate. [Dataset audit](../docs/DATASET_AUDIT.md) · [Baseline aggregate](model-research/independent-baseline.json) · [Compact aggregate](model-research/independent-candidate.json)

## Pretrained features and compute

CodeBERT's original training covers Python, Java, JavaScript, PHP, Ruby and Go. The C transfer probe froze the Microsoft encoder, mean-pooled the first 128 token positions and fitted balanced logistic regression on 384 Devign train functions. Validation used a separate deterministic sample of 192 Devign functions, including 85 positives. It recorded F1 0.3582, recall 0.2824, FPR 0.2336 and ROC-AUC 0.5001 at threshold 0.62. The run took 161.766 seconds and reported 1,421.8 MiB RSS at completion. The token limit truncated 316 train and 163 validation examples. The small sample and heavy truncation limit interpretation. Compare this result within the stated probe scope. [Probe aggregate](model-research/codebert-probe.json) · [CodeBERT paper](https://aclanthology.org/2020.findings-emnlp.139/) · [Microsoft checkpoint revision](https://huggingface.co/microsoft/codebert-base/tree/3b0952feddeffad0063f274080e3c23d75e7eb39)

Full fine-tuning and a hybrid GGNN with pretrained embeddings remain unmeasured. This workstation has a GTX 1060 with 3 GiB, CPU PyTorch and no verified authenticated accelerator session. [Kaggle notebook GPU usage](https://www.kaggle.com/docs/efficient-gpu-usage) · [Colab quotas](https://research.google.com/colaboratory/faq.html)
