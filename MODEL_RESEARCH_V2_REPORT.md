# ISVD model research V2

## Scope and stable baseline

The accepted local demonstration is the hybrid detector at `659827c` with 52 passing tests and 41 preserved history entries. It recovered all four reported manual misses. Its independent F1 of 0.1818 and 0.2128 remains below the 0.70 release gate. This cycle preserves that checkpoint, SQLite compatibility and the existing application workflow. [Stable baseline and rollback](docs/STABLE_HYBRID_BASELINE.md) · [Previous model and hybrid comparisons](HYBRID_DETECTION_REPORT.md)

## Verified GPU operation

The private free Colab session connected to a Tesla T4 with PyTorch `2.14.1+cu130`. A CUDA tensor check returned the expected sum of 16.0. A separate real UniXcoder-base-nine LoRA job verified the pinned model digest, performed four GPU optimizer updates and checked that adapter weights changed. It used 16 public FFmpeg development examples and 16 QEMU validation examples from the pinned Devign distribution. Ten training and six validation functions exceeded the 256-position prefix window. Peak allocated CUDA memory was 858.2 MiB. The smoke job classified six of 16 validation rows correctly. Its size and purpose make it an operational check. Kaggle required phone verification for GPU and internet availability on this account. [GPU training guide](GPU_TRAINING_GUIDE.md)

The repository workflow at `7e3f967` completed a separate 128-train, 192-validation smoke with eight finite updates. It then ran two UniXcoder epochs on 2,048 DiverseVul training functions and 1,024 grouped validation functions. Both epochs produced 128 updates. The training run took 229 seconds and peaked at 757.6 MiB of allocated CUDA memory. Epoch 2 had the highest validation F1 at 0.1978 with FPR 0.1313, FNR 0.4706, ROC-AUC 0.7806 and average precision 0.0992. At threshold 0.62 it returned 18 true positives, 16 false negatives, 130 false positives and 860 true negatives. Epoch 1 reached F1 0.1639 at FPR 0.1919. Its ROC-AUC and average precision were slightly higher. These are validation measurements with 34 positives.

The 256-position chunked UniXcoder run covered 301,807 of 342,789 validation tokens for negative functions and 20,256 of 28,839 for positives. Complete coverage held for 958 of 990 negatives and 29 of 34 positives. The six-window cap disproportionately affected the positive class. This issue remains visible in the training reports.

| Encoder and window | Epoch | F1 | FPR | Recall | ROC-AUC | Average precision | Validation tokens covered, neg. / pos. |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| UniXcoder, 256 prefix | 1 | 0.1667 | 0.0323 | 0.1765 | 0.7568 | 0.1206 | 45.5% / 25.9% |
| UniXcoder, 512 prefix | 1 | 0.1871 | 0.0929 | 0.3824 | 0.7866 | 0.1197 | 64.7% / 43.0% |
| UniXcoder, 256 chunks | 1 | 0.1639 | 0.1919 | 0.5882 | 0.7859 | 0.1018 | 88.0% / 70.2% |
| UniXcoder, 256 chunks | 2 | 0.1978 | 0.1313 | 0.5294 | 0.7806 | 0.0992 | 88.0% / 70.2% |
| CodeBERT, 256 chunks | 1 | 0.2000 | 0.0202 | 0.1765 | 0.7709 | 0.1383 | 81.8% / 60.9% |

All five rows used the same 2,048 training and 1,024 validation functions and the same seed. Tokenizer-dependent coverage is measured within each encoder. Extending UniXcoder's prefix at the same epoch increased coverage and recall. Chunking preserved more positive-class input and increased recall again, while the selected operating point introduced more false alerts. CodeBERT's highest measured F1 on this partition came from detecting six positives. The F1 difference between CodeBERT and the two-epoch UniXcoder run is small and the error profiles differ. [GPU validation metrics and checksums](reports/research-v2/gpu-validation.json)

The full-development UniXcoder run used six 512-position chunks at most, all 4,015 training functions and all 4,934 validation functions with 194 positives. It completed 502 finite updates in 507.5 seconds on the T4 and peaked at 1,206.0 MiB allocated. At the validation-selected threshold of 0.34, epoch 2 reached **F1 0.1899**, FPR 0.1662, precision 0.1156, recall 0.5309, FNR 0.4691, accuracy 0.8218, ROC-AUC 0.7574 and average precision 0.1010. It caught 103 positives, missed 91 and flagged 788 negatives. Positive validation token coverage reached 87.2%. Additional tokens and training data did not bring the validation operating point close to the target. [Full-development run and checksums](reports/research-v2/gpu-full-development.json)

## Corpus provenance

The pinned public DiverseVul and Big-Vul mirrors are checked against their public artifact digests. The primary DiverseVul research release is the development corpus. Big-Vul is reserved independently with annotated C rows and project, commit and clone exclusions. NIST Juliet 1.3 is audited as a separate synthetic archive. Its public-domain and CC0 terms do not change the upstream licenses on the real-world corpora. The real-world mirrors do not provide blanket redistribution clearance for each upstream excerpt. The workflow fetches public data directly for private computational research and keeps raw source outside Git and out of published reports. [DiverseVul publisher](https://github.com/wagner-group/diversevul) · [Big-Vul publisher](https://github.com/ZeoVan/MSR_20_Code_vulnerability_CSV_Dataset) · [NIST Juliet 1.3](https://samate.nist.gov/SARD/test-suites/112)

The project and commit metadata are treated as grouping keys. The normalized clone check compares C token structure, and the approximate check uses shingle Jaccard against bounded candidate buckets. C and C++ provenance are tracked separately where language metadata exists. For the DiverseVul mirror, C syntax acceptance is the observed input boundary. Missing build context can affect both vulnerability labels and analyzer coverage. A fixed snippet is paired with its before-version inside a single external corpus, with a separate count for changed, parseable pairs. The design keeps full project groups and avoids using synthetic template entries to estimate real-world detection quality.

| Partition | Corpus | Functions | Positives | Projects | Commits |
| --- | --- | ---: | ---: | ---: | ---: |
| Training | DiverseVul | 4,015 | 803 | 253 | 584 |
| Validation | DiverseVul | 4,934 | 194 | 84 | 242 |
| Sealed final evaluation | Big-Vul | 9,629 | 569 | 201 | 1,063 |

DiverseVul started at 330,492 rows and Big-Vul at 217,007. The scope filter excluded 81,747 DiverseVul and 110,143 Big-Vul functions after language and metadata checks and project and commit exclusions. The audit excluded 47 validation cross-commit or near-clone overlaps. It excluded 369 Big-Vul before-side clones and two additional fixed-side clones against development and historical sources. The final reservation includes 464 changed, parseable fixed partners. The chosen mirror does not expose fixed partners or source language for DiverseVul. Project slugs can collapse unrelated projects with similar names, fork aliases can survive grouping, and the approximate pass reported 136,578 capped bucket events. Remaining leakage and prevalence shift limit the strength of conclusions. [Dataset audit](reports/research-v2/dataset-audit.json)

Juliet contains 54,484 C and 46,399 C++ case source files across 118 combined CWE categories. Its manifest lists 64,123 cases and includes flaw annotations on 38,826 C file entries and 25,299 C++ file entries. These are manifest annotations at file and line level. The archive can contain several functions or files per case. The audit groups source filenames by template family and keeps synthetic material out of the real-world GPU training and final evaluation. [Juliet audit](reports/research-v2/juliet-audit.json)

## Analysis of isolated functions

On the same 1,024 DiverseVul validation functions used in the GPU run, Clang completed 33, diagnosed missing project types or symbols on 973, and returned another source parse or type-check diagnostic on 18. A separate recheck classified all 18 as input diagnostics. The 1,024 calls returned no unclassified engine failures or local resource-limit outcomes. The validated submission boundary had already screened unsupported functions. Cppcheck completed 1,019, contract checks completed all 1,024, and Joern provided both graph representations for 1,008. The GGNN, dependency-aware GGNN, static union and stable hybrid share the matched subset of 1,003 rows and 31 positives. [Validation comparison](reports/research-v2/validation-baselines.json)

The context smoke used zlib 1.3.1 at `51b7f2abdade71cd9bb0e7a373ef2610ec6f9daf`. The production configuration of `crc32.c` using the project's genuine `Z_SOLO` profile and headers completed Clang 21.1.8 static analysis with zero diagnostics. Three isolated functions from that unit, `multmodp`, `x2nmodp` and `crc32`, were rejected by the submission parser because their signatures depend on project macros. This establishes feasibility for an upstream translation unit and illustrates a separate input-scope loss. Missing declarations in the supported validation rows require an exact checkout, generated headers where applicable, and project compilation flags. The probe used analyze mode with no object files, build scripts or executed code. [zlib release](https://github.com/madler/zlib/releases/tag/v1.3.1) · [Clang Static Analyzer](https://clang.llvm.org/docs/ClangStaticAnalyzer.html)

The matched graph results on DiverseVul were F1 0.1548 at FPR 0.1152 for the frozen GGNN, 0.1474 at FPR 0.1492 for the dependency-aware GGNN, 0.0870 at FPR 0.0134 for the static union and 0.1667 at FPR 0.1265 for the hybrid. The GPU run covers the 1,024 requested rows. Direct ranking comparisons with the graph models require evaluation on their common support.

## Matched score fusion

Reloading the saved CodeBERT adapter on the T4 reproduced the 1,024-row confusion matrix and average precision exactly. The score comparison kept 1,003 rows with both graph scores and the required static outputs. Each candidate used the same project split, with 712 functions in 36 calibration projects and 291 in 30 validation projects. Logistic score fusion standardized each feature on the calibration side and fitted weights and thresholds there. The CodeBERT checkpoint had previously been selected using the broader development validation set. The grouped study measures the additional components under shared support and remains development evidence.

| Configuration | F1 | FPR | Recall | Project bootstrap 95% F1 interval |
| --- | ---: | ---: | ---: | ---: |
| CodeBERT | 0.1053 | 0.0180 | 0.0769 | 0.0000–0.3333 |
| Frozen GGNN | 0.1481 | 0.0432 | 0.1538 | 0.0000–0.3000 |
| Dependency-aware GGNN | 0.0000 | 0.0180 | 0.0000 | 0.0000–0.0000 |
| CodeBERT and frozen GGNN | 0.1600 | 0.0360 | 0.1538 | 0.0000–0.3200 |
| CodeBERT and dependency-aware GGNN | 0.0870 | 0.1115 | 0.1538 | 0.0000–0.1951 |
| CodeBERT, frozen GGNN and static features | 0.1600 | 0.0360 | 0.1538 | 0.0000–0.3200 |
| CodeBERT or static evidence | 0.1818 | 0.0612 | 0.2308 | 0.0000–0.3158 |

The earlier motif experiment altered normalization as well as feature composition. This controlled score-level comparison uses the same rows, preprocessing and fusion fit. The dependency-aware variant added false positives with the same recall as the frozen-score combination. Adding the static feature to frozen-score fusion gave the same operating point with weaker ROC-AUC. The simple static evidence union recovered three of 13 positives and raised false positives. The intervals are wide on this sample and the validation results support keeping the stable model. The report includes annotated category support, recall, full confusion matrices and ranking metrics. [Fusion validation evidence](reports/research-v2/fusion-validation.json)

The native replay on an isolated SQLite history published a `CWE-369` review finding in 2.953 seconds, then returned guidance that matched the clipboard. The guarded fixture finished in 3.984 seconds with no findings. Edge also rejected both unsupported inputs. The live primary history remains intact. [Verification](reports/TESTING.md)

## Acceptance

The independent gate remains F1 ≥ 0.70 and FPR ≤ 0.25. The weak validation operating points did not justify opening the reserved Big-Vul cohort or replacing the active GGNN. The previous independent results remain the applicable release evidence. The usability study, Product Owner sign-off and academic approval remain pending.

The Colab runtime wrote and hashed `isvd-v2-full-development-checkpoint.tar.gz` and `isvd-v2-validation-checkpoints.tar.gz`. It retained the epoch directories and optimizer state, and reloaded the CodeBERT adapter successfully. The Codex browser did not expose a completed local download after attempts through the Files menu and Colab's download function. A workstation copy of the GPU weights is unverified. The private session and deterministic launch files provide a recovery path. [Private Colab notebook](https://colab.research.google.com/drive/1E2YHBdFp5dlhVmf-kkvQYv_-YibSIOVm) · [Training and recovery instructions](GPU_TRAINING_GUIDE.md)
