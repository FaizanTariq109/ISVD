# ISVD model research V2

## Scope and stable baseline

The accepted local demonstration is the hybrid detector at `659827c` with 52 passing tests and 41 preserved history entries. It recovered all four reported manual misses. Its independent F1 of 0.1818 and 0.2128 remains below the 0.70 release gate. This cycle preserves that checkpoint, SQLite compatibility and the existing application workflow. [Stable baseline and rollback](docs/STABLE_HYBRID_BASELINE.md) · [Previous model and hybrid comparisons](HYBRID_DETECTION_REPORT.md)

## Verified GPU operation

The private free Colab session connected to a Tesla T4 with PyTorch `2.14.1+cu130`. A CUDA tensor check returned the expected sum of 16.0. A separate real UniXcoder-base-nine LoRA job verified the pinned model digest, performed four GPU optimizer updates and checked that adapter weights changed. It used 16 public FFmpeg development examples and 16 QEMU validation examples from the pinned Devign distribution. Ten training and six validation functions exceeded the 256-position prefix window. Peak allocated CUDA memory was 858.2 MiB. The smoke job classified six of 16 validation rows correctly. Its size and purpose make it an operational check. Kaggle required phone verification for GPU and internet availability on this account. [GPU training guide](GPU_TRAINING_GUIDE.md)

## Corpus provenance

The pinned public DiverseVul and Big-Vul mirrors are checked against their public artifact digests. The primary DiverseVul research release is the development corpus. Big-Vul is reserved independently with annotated C rows and project, commit and clone exclusions. NIST Juliet 1.3 is audited as a separate synthetic archive. Its public-domain and CC0 terms do not change the upstream licenses on the real-world corpora. The real-world mirrors do not provide blanket redistribution clearance for each upstream excerpt. The workflow fetches public data directly for private computational research and keeps raw source outside Git and out of published reports. [DiverseVul publisher](https://github.com/wagner-group/diversevul) · [Big-Vul publisher](https://github.com/ZeoVan/MSR_20_Code_vulnerability_CSV_Dataset) · [NIST Juliet 1.3](https://samate.nist.gov/SARD/test-suites/112)

The project and commit metadata are treated as grouping keys. The normalized clone check compares C token structure, and the approximate check uses shingle Jaccard against bounded candidate buckets. C and C++ provenance are tracked separately where language metadata exists. For the DiverseVul mirror, C syntax acceptance is the observed input boundary. Missing build context can affect both vulnerability labels and analyzer coverage. A fixed snippet is paired with its before-version inside a single external corpus, with a separate count for changed, parseable pairs. The design keeps full project groups and avoids using synthetic template entries to estimate real-world detection quality.

## Acceptance

The independent gate remains F1 ≥ 0.70 and FPR ≤ 0.25. A candidate selected on validation must face a fresh reserved test cohort with enough positives before promotion. The GGNN, dependency-aware GGNN and static engine are retained for comparison. The previous graph fusion changed both scaling and feature composition. A fair future comparison needs the same encoder, same input windows, same data and optimizer, and matched normalization and fit on validation. The usability study, Product Owner sign-off and academic approval remain pending.
