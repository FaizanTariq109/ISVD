# Dataset audit

## Hybrid follow-up cohorts

The historical material below remains frozen. The hybrid evaluation reserved 61 functions from 24 project slugs with no records in the previously evaluated PrimeVul cohort. The supplemental stratum reserved 127 functions from 17 projects with disjoint commits and excluded the project-stratum commits. Both filtered Devign and prior-cohort normalized exact and approximate clones. Neither was used for detector selection or model fitting. The remaining 60 and 123 matched functions include three and 24 positives, respectively. Project slugs and capped clone search can miss upstream aliases. See [hybrid evaluation](../HYBRID_DETECTION_REPORT.md#measured-results).

Juliet 1.3 provides source/sink templates across many CWEs and works for a separate family-level synthetic benchmark. Keep variants and good/bad siblings together and record any changes made to isolate a function. Its public-domain and CC0 terms are documented by NIST. Big-Vul and DiverseVul provide larger real-world function corpora. Their project and patch history can overlap with other corpora and their upstream code requires a license review before redistribution. Neither was used to train this round. [NIST Juliet](https://samate.nist.gov/SARD/test-suites/112) · [Big-Vul](https://github.com/ZeoVan/MSR_20_Code_vulnerability_CSV_Dataset) · [DiverseVul](https://github.com/wagner-group/diversevul)

## Devign training distribution

The pinned CodeXGLUE distribution contains 27,318 functions from FFmpeg and QEMU. The audit removed 4,988 records with unsupported syntax or scope, 23 oversized records, 154 members of exact duplicate groups with conflicting labels, and four redundant exact duplicates. It retained 22,149. A project and commit group, normalized clone group, or detected near-clone group stays in one partition. The audit found 8,799 connected groups, including one with 3,603 functions. It performed 925 near-duplicate unions, with capped candidate buckets in 445 cases. The integration test verifies split disjointness for grouped records and project–commit pairs. [Pinned CodeXGLUE dataset](https://huggingface.co/datasets/google/code_x_glue_cc_defect_detection/tree/69bd48c03223c2104342acd9a807caf61ac3efb8) · [Devign paper](https://proceedings.neurips.cc/paper/2019/hash/49265d2447bc3bbfe9e76306ce40a31f-Abstract.html)

| Partition | Functions after audit | Positive | Negative | Joern supported |
| --- | ---: | ---: | ---: | ---: |
| Train | 16,109 | 7,064 | 9,045 | 16,035 |
| Validation | 2,902 | 1,336 | 1,566 | 2,888 |
| Original test | 3,138 | 1,376 | 1,762 | 3,123 |

The supported validation fold contains 1,334 positives and 1,554 negatives. The supported train fold contains 7,032 positives and 9,003 negatives. All folds contain both projects. The test results were already known when this work began. New checkpoint and threshold selection used the validation fold only. Function labels derive from upstream examples and may miss caller or patch context. A negative label represents the dataset annotation. The single-function validator and Joern support checks further change the population being measured.

## Independent PrimeVul C cohort

PrimeVul provides a test shard from projects outside this training setup. ISVD prepared a subset from its public test data with a separate source digest, deterministic ordering and a frozen graph cohort. The input came from a pinned public mirror of the authors’ dataset. SHA-256 of the JSONL is `c9dcab5ee897da36eccf0dbb3b510de2dab66a7dec681af29a7a28c8a53331c4`. The cohort JSON digest is `0fd9eb34a9f13fb66115e0ac899207a7c65ec303b6fa09a120b83ce52b3ff770`. [PrimeVul paper](https://arxiv.org/abs/2403.18624) · [Authors’ dataset repository](https://github.com/DLVulDet/PrimeVul) · [Pinned test mirror](https://huggingface.co/datasets/colin/PrimeVul/blob/4fd7158322872d711e90f091dbd8673ef32cb1be/primevul_test.jsonl)

| Audit step | Count |
| --- | ---: |
| Input rows | 24,788 |
| Outside `.c` file scope | 9,715 |
| Unsupported standalone C | 7,479 |
| Devign project slug or commit | 445 |
| Detected normalized exact or approximate Devign clone | 103 |
| Internal normalized duplicates removed | 771 |
| Internal normalized clones with conflicting labels removed | 9 |
| Eligible after filters | 6,266 |
| Selected by hash of protocol identifier and row ID | 1,536 |
| Joern rejects | 25 |
| Evaluated | 1,511 |
| Positive / negative / project slugs | 31 / 1,480 / 84 |

The approximate cross-corpus clone check uses five-token shingles, eight anchors, bounded buckets and Jaccard similarity of at least 0.88. Project matching uses slugs and known Devign commit hashes. Unknown mirrors, wider clones and near duplicates outside the candidate search can remain. The lower positive prevalence and few positive cases make F1 and recall sensitive to individual predictions. This subset implements the ISVD function scope and local resource limit. It cannot be compared directly with benchmark results on the complete or paired PrimeVul protocols.

Keep source shards, selection IDs, cached graphs and weights in the ignored workspace directories. Published results contain aggregate counts and hashes. Check dataset and upstream source notices for any additional use. Reproduction commands are in [Training](TRAINING.md).
