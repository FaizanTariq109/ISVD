# ISVD hybrid detection report

The hybrid engine combines the frozen GGNN with Cppcheck, Clang Static Analyzer and conservative source-contract checks. High-confidence analyzer diagnostics and potential contract findings remain visible when the GGNN score is low. The application retains each detector’s evidence and availability and displays the neural score separately. Joern now exports additional reaching-definition and control-dependence edges while keeping the original feature input intact.

## Manual failure diagnosis

Eight consecutive C scans were recovered from the authorized local history, including four labeled for review and four safer counterparts. The replay used the original baseline checkpoint at threshold 0.53. The baseline scores matched the stored scores exactly. The original graph did not contain a recorded dependency export. Fresh AST and CFG exports agreed node for node and edge for edge, with and without the new overlay. Manual scan source and IDs remain local. Input rejected before a scan is created cannot be recovered from scan history.

| Manual case | Stored GGNN score | Joern nodes | AST / CFG edges | Reaching definitions / control dependencies | Evidence found during replay |
| --- | ---: | ---: | ---: | ---: | --- |
| Unchecked copy into fixed capacity | 0.094377 | 14 | 13 / 9 | 24 / 0 | Potential string capacity finding |
| Bounded string copy | 0.174696 | 24 | 23 / 17 | 41 / 7 | No matching static finding |
| Use after free | 0.472292 | 28 | 27 / 21 | 37 / 11 | Analyzer-reported lifetime finding |
| Corrected memory lifetime | 0.475549 | 28 | 27 / 21 | 37 / 11 | No matching static finding |
| Unchecked array index | 0.184395 | 23 | 22 / 18 | 34 / 0 | Potential index range finding |
| Checked array index | 0.264962 | 35 | 34 / 30 | 60 / 10 | No matching static finding |
| Unguarded integer divisor | 0.483354 | 11 | 10 / 5 | 17 / 0 | Potential nonzero-divisor finding |
| Simple maximum | 0.509941 | 16 | 15 / 9 | 25 / 4 | No matching static finding |

The frozen GGNN returned four false negatives and four true negatives on these eight labeled examples. The evidence points to model discrimination and representation limits. A lower cutoff that catches the unguarded divisor also flags the supplied maximum function, which scored higher. AST and CFG do not directly prove lifetime, feasible index ranges, object capacities or nonzero divisors. The rerun does not show a thresholding, feature encoding or PC-specific inference fault. These eight cases are diagnostic regressions and cannot estimate independent performance.

## Detectors and decision policy

| Detector | Role | Scope |
| --- | --- | --- |
| Joern 4.0.707 | AST and CFG for the trained GGNN. Additional bounded reaching definitions and control dependencies for evidence and representation research. | One function with isolated directives. Dependency coverage is shown separately. The deployed GGNN still uses its original feature schema. |
| Cppcheck 2.22.0 | Native static evidence from a restricted set of checks for memory and arithmetic errors. | Value flow and modeled standard library. Caller and build context are unavailable. |
| Clang Static Analyzer 21.1.8 | Path-sensitive native cross-check, including allocation lifetime, indexing, null dereference and division. | One translation unit with a small local library declaration model and an LP64 target. |
| Source contracts | Flags a potential fixed-array or copy capacity issue, or an unproved nonzero integer divisor. | Tracks direct parameters, constant local lengths and recognized branch facts. Unmodeled caller contracts can change the assessment. |
| Frozen GGNN | Separate thresholded detection and uncalibrated score. | Existing unchanged checkpoint and AST/CFG encoder. |

Each static finding carries analyzer, rule, category, CWE, severity, certainty, line, optional column and a source excerpt. A confirmed static finding means a native analyzer reported a modeled violation. It does not establish exploitability. Potential findings describe missing checks or a conditional diagnostic. Static findings raise a review label without waiting for the neural score. When only the GGNN fires, the UI identifies a model-only result. Missing core components without a review finding produce an incomplete result. The confidence labels are categorical and there is no fused probability.

Native tools run without an elevated account, use fixed argument vectors in disposable workspaces and receive source with preprocessing directives masked. Windows runs monitor memory, output size, wall time and cancellation. Clang enters its static analyzer directly through `-cc1 -analyze`. Submitted C is neither compiled to executable code nor run. The workspace and resource limits do not constitute a separate OS identity or hardened multi-tenant sandbox.

Guidance stays asynchronous. Phi-3 Mini receives selected reported findings and nearby source lines when static evidence exists. Its quotes must match a supplied finding line. The displayed summary comes from the matched static finding. Phi-3 Mini supplies remediation text for review. The report and main verdict persist on cancellation, malformed output or timeout.

## Evidence protocol

- Retained the original Devign and previously evaluated PrimeVul artifacts as historical evidence. Reserved 61 functions from 24 unused projects and a supplemental 127-function commit-disjoint selection from 17 projects. Hash ordering was independent of labels. The supplement can share projects but excludes Devign and prior-evaluation commits, the project-stratum commits and detected clones. The project stratum has only three positives before graph filtering.
- The reservation excludes normalized exact copies and applies a capped shingle-based near-clone search against Devign and the previous cohort. Approximate matching and project slugs can miss upstream mirrors. The evaluated support and tool coverage are reported explicitly.
- Measure GGNN, native analyzers, source contracts, static union and hybrid outputs separately. Discrete decisions have operating points, while the neural score supports ROC-AUC and a precision–recall curve. Manual paired regressions are separate from both held-out strata.

## Measured results

The hybrid matched all eight manual C labels during replay, including all four reported weaknesses. Cppcheck and Clang independently reported the use-after-free. The other three review cases produced potential contract findings. The eight cases informed development and the result measures regression coverage only. An independently authored use-after-free fixture with a return dereference was reported by Clang and missed by Cppcheck, demonstrating complementary local coverage.

| Holdout and detector | Matched support / positive | Accuracy | Precision | Recall | F1 | FPR | FNR | ROC-AUC | TP / FP / FN / TN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Project complement, GGNN | 60 / 3 | 0.8667 | 0.1429 | 0.3333 | 0.2000 | 0.1053 | 0.6667 | 0.7953 | 1 / 6 / 2 / 51 |
| Project complement, static union | 60 / 3 | 0.9333 | 0.0000 | 0.0000 | 0.0000 | 0.0175 | 1.0000 | — | 0 / 1 / 3 / 56 |
| Project complement, hybrid | 60 / 3 | 0.8500 | 0.1250 | 0.3333 | 0.1818 | 0.1228 | 0.6667 | — | 1 / 7 / 2 / 50 |
| Commit complement, GGNN | 123 / 24 | 0.7154 | 0.2381 | 0.2083 | 0.2222 | 0.1616 | 0.7917 | 0.6141 | 5 / 16 / 19 / 83 |
| Commit complement, static union | 123 / 24 | 0.7480 | 0.0000 | 0.0000 | 0.0000 | 0.0707 | 1.0000 | — | 0 / 7 / 24 / 92 |
| Commit complement, hybrid | 123 / 24 | 0.6992 | 0.2174 | 0.2083 | 0.2128 | 0.1818 | 0.7917 | — | 5 / 18 / 19 / 81 |

Cppcheck and the source-contract checker completed on all 188 reserved cases. On matched support, Cppcheck accounted for the static union’s decisions and the contracts did not fire. Joern rejected one project case and four commit cases. Clang completed on one project case and three commit cases. Coverage was too low to estimate its independent F1. The hybrid recovered zero additional held-out positives and increased false alarms in both strata. Both strata meet the FPR cap at the frozen operating point, and both miss the F1 target of 0.70. [Project aggregate and category counts](reports/hybrid/project-complement.json) · [Commit aggregate and category counts](reports/hybrid/commit-complement.json)

A separate, deterministic Devign validation audit ran Clang on 48 supported functions. It completed three and reported missing project declarations or types on the other 45. The UI now displays this limitation in the detector’s own status using a controlled message. The app avoids inventing missing project types, and the diagnostic change preserves the existing review decision and published holdout scores.

On the commit stratum, the hybrid flagged 0 of 3 annotated use-after-free examples, 0 of 1 double-free examples, 1 of 5 null-dereference examples and 2 of 3 out-of-bounds write examples. These are function-level hits among annotated positives. Multiple categories can apply to one function, and the neural model predicts the review label without identifying a CWE. Static evidence is source-limited by missing build and caller context. PrimeVul commit-based labels can also depend on behavior outside the isolated function.

![Commit complement precision–recall curve and discrete detector points](reports/hybrid/commit-complement.png)

## Representation study and datasets

The controlled Devign probe trained paired logistic models with the same hashed motifs and split. The AST/CFG version reached validation F1 0.3857 and FPR 0.2404. Adding reaching definitions and control dependence gave F1 0.4276 and FPR 0.2500. The matched set had 383 of 384 requested training functions and all 192 validation functions. The measured auxiliary edges were 268,246 reaching definitions and 80,223 control dependencies. Total extraction and fitting took 88.039 seconds. This is a small validation result and the experimental classifier was kept out of the live decision. [Probe aggregate](reports/hybrid/dependency-probe.json)

NIST Juliet C/C++ 1.3 provides template families and public-domain/CC0 terms. It is a fit for separate category testing if good/bad siblings and flow variants stay in the same partition. Many cases require shared headers or multiple functions. The full archive transfer could not be verified during this round. Big-Vul links fixes to CVEs and DiverseVul expands repository coverage. Their upstream code and patch-derived labels require license, project, commit and clone checks before use. Neither corpus was fitted or scored here. Microsoft’s C-aware UniXcoder-base-nine is a candidate frozen encoder for a graph-feature comparison. The previous CodeBERT probe and the current local dependency study are the verified runs. [NIST Juliet](https://samate.nist.gov/SARD/test-suites/112) · [Big-Vul dataset](https://github.com/ZeoVan/MSR_20_Code_vulnerability_CSV_Dataset) · [DiverseVul source and paper](https://github.com/wagner-group/diversevul) · [Microsoft UniXcoder](https://github.com/microsoft/CodeBERT/tree/master/UniXcoder)

## 14 December representation follow-up

The matched comparison used 1,023 grouped training functions and 256 validation functions, including 121 validation positives. One requested training function lacked a complete layered graph. Both compact GGNNs used hidden size 32, two propagation steps, dropout 0.35, learning rate 0.0015, seed 2026 and the same validation threshold policy. The only configured feature change was the addition of reaching-definition and control-dependence edges in both directions.

| Representation | Validation F1 | Recall | FPR | ROC-AUC | Epoch | Fit seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| AST + CFG GGNN | 0.3696 | 0.2810 | 0.2148 | 0.5352 | 1 | 13.733 |
| AST + CFG + dependencies GGNN | 0.3587 | 0.2727 | 0.2222 | 0.5444 | 3 | 22.400 |

At its selected operating point, the dependency GGNN found one fewer positive and added one false positive. The larger linear motif run recorded F1 0.2841 with AST/CFG and 0.2890 with auxiliary edges. The earlier small motif gain did not carry over to the larger neural comparison. The alternate dependency checkpoint completed a real loopback inference using the required Joern layer. The active checkpoint stays unchanged. No holdout was reopened. [GGNN ablation](reports/hybrid/dependency-ggnn-ablation.json) · [Larger motif probe](reports/hybrid/dependency-motifs-larger.json)

The frozen C-aware UniXcoder probe used the same 384 training and 192 validation rows as the earlier CodeBERT probe. Its 128-position encoder input reserved four positions for mode and boundary tokens. The limit truncated 296 training and 156 validation functions. The run took 216.735 seconds and used 1,478.4 MiB RSS at completion. [Pinned UniXcoder checkpoint](https://huggingface.co/microsoft/unixcoder-base-nine/tree/5f0dc256eb0904af496d427451da5d7f90261676) · [Probe results](reports/hybrid/unixcoder-graph-probe.json)

| Features on the shared validation sample | F1 | Recall | FPR | ROC-AUC |
| --- | ---: | ---: | ---: | ---: |
| Frozen CodeBERT, earlier probe | 0.3582 | 0.2824 | 0.2336 | 0.5001 |
| AST/CFG motifs | 0.3485 | 0.2706 | 0.2243 | 0.5437 |
| Frozen UniXcoder-base-nine | 0.4234 | 0.3412 | 0.2150 | 0.5171 |
| Normalized UniXcoder features plus AST/CFG motifs | 0.3609 | 0.2824 | 0.2243 | 0.5436 |

UniXcoder alone had the highest validation F1 in this sample and modest ranking performance. The combined feature recipe had higher ROC-AUC and lower F1 than UniXcoder alone at the selected operating points. The encoder-only fit used unnormalized embeddings, while the combination normalized each feature block before fitting. These are comparisons of complete feature recipes. Thresholds were selected on validation and are uncalibrated. Heavy truncation and small support limit confidence in transfer. These probes do not change the deployed detector or its independent results.

## Application verification

The 14 December suite passed 52 tests, including real Joern, Cppcheck and Clang runs, missing declaration diagnostics, dependency checkpoint compatibility, migration, native deadlines, partial results and browser evidence navigation. The earlier hybrid live browser replay showed the flagged divisor in 8.000 seconds at GGNN score 0.358407. The source-contract finding identified CWE-369, the source-grounded guidance matched the clipboard, the guarded counterpart finished in 2.968 seconds without a flag, and two invalid inputs were rejected. The local v2 database and rollback v1 backup each retained all 41 original rows and passed SQLite integrity and foreign-key checks.

## Reproduction

~~~powershell
.\scripts\setup.ps1 -Development
.\scripts\setup-analyzers.ps1
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m evaluation.hybrid_replay --until '2026-12-13T10:08:59.869+00:00'
.venv/Scripts/python.exe -m evaluation.hybrid_holdout reserve
.venv/Scripts/python.exe -m evaluation.hybrid_holdout reserve --stratum commit
.venv/Scripts/python.exe -m evaluation.hybrid_holdout evaluate --checkpoint artifacts/full --output reports/hybrid/project-complement.json
.venv/Scripts/python.exe -m evaluation.hybrid_holdout evaluate --stratum commit --checkpoint artifacts/full --output reports/hybrid/commit-complement.json
.venv/Scripts/python.exe -m evaluation.dependency_probe --output reports/hybrid/dependency-probe.json
~~~

The replay timestamp identifies the end of the original local sequence. Dataset and checkpoint prerequisites are in [Training](docs/TRAINING.md). The hybrid workflow extends the SRS engine and warrants academic review. The five-person study and Product Owner acceptance remain pending.
