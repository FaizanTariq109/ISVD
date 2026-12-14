# Requirements traceability

V4 added source shortcut and paired robustness audits outside the live workflow. Its selected model reached development validation F1 0.1068 and FPR 0.2454. The independent NFR-05 target remains open, with the Big-Vul reservation still sealed. The existing live detector, history schema and remediation flow retain their prior verification. [V4 evidence](../MODEL_RESEARCH_V4_REPORT.md)

The V2 research workflow adds pinned CUDA training and a local sealed evaluation. FR-06 labels the live value as the uncalibrated GGNN score. FR-07 and FR-08 add evidence-specific remediation checks while preserving asynchronous guidance. The new development validation metrics and the reserved Big-Vul population do not satisfy NFR-05. [V2 research evidence](../MODEL_RESEARCH_V2_REPORT.md)

The hybrid extension preserves the SRS app workflows and adds native evidence, partial detections, analyzer disagreement and an optional model-only mode. FR-04 uses Joern AST and CFG for the frozen GGNN and exports bounded auxiliary dependency edges. FR-05 keeps the original score and adds a separate review decision. FR-06 through FR-08 expose detector evidence and constrain guidance to actual source lines. FR-09 through FR-12 were retested with migration, optional detectors and independent guidance. NFR-05 remains unmet. The five-person workflow and Product Owner sign-off remain pending. The hybrid design change requires academic review. [Hybrid evidence and verification](../HYBRID_DETECTION_REPORT.md)

The implementation references SRS v1.0. Test status reflects current observed evidence. See reports/TESTING.md and OVERNIGHT_REPORT.md for execution details.

| SRS ID | Implementation | Acceptance evidence | Status |
| --- | --- | --- | --- |
| FR-01 / AT-01 | Paste and clear in app/static | Browser P01 and clear test | Passed |
| FR-02 / AT-02 | Raw UTF-8 upload and remove in app/main.py and app/static | Browser P02 and REST tests | Passed |
| FR-03 / AT-03 | Source validation in src/isvd/source.py | Empty, encoding, exact boundary, oversized, syntax and function count tests | Passed |
| FR-04 / AT-04 | Joern bridge and shared features in joern/ and src/isvd | Real Joern smoke and PyG integration | Passed |
| FR-05 / AT-05 | GGNN and safetensors in src/isvd/model.py, training/ and evaluation/ | Versioned weights, fixed validation threshold and 3,123 held-out results | Passed |
| FR-06 / AT-06 | Result and score view in app/static | Both labels, score semantics, provenance and digest-matched Model page | Passed |
| FR-07 / AT-07 | Local ICL, schema and grounding in src/isvd/explanation.py | Live Phi-3 Mini passed three grounded explanation trials. Mocked failures preserved classification. | Passed |
| FR-08 / AT-08 | Fix guidance and copy in app/static | Labeled UI fixture and live Phi-3 remediation copied through Edge and compared with the saved record. | Passed |
| FR-09 / AT-09 | SQLite persistence and history | Transaction, reload and browser P07–P08 | Passed |
| FR-10 / AT-10 | Search, label filter and reopen | REST and browser tests | Passed |
| FR-11 / AT-11 | Explicit deletion and cascade | Rollback, cascade and browser confirmation/cancel | Passed |
| FR-12 / AT-12 | Polling, work states, cancellation and retry | Early result, bounded guidance, stop/restart recovery, missing-model test, browser P04/P10 and guidance stop | Passed |
| NFR-01 | Typed input, graph, model and timeout failures | Unit, API and browser tests | Passed |
| NFR-02 | Foreign keys, transactions, delete cascade | SQLite test with rollback and table assertions | Passed |
| NFR-03 | Deterministic eval-mode score | Inference parity test with actual safetensors | Passed |
| NFR-04 | 64 KiB bound, timeouts and latency | Bounds tested. Current detection-only median 2.233 s and p95 2.451 s over 20. The current flagged run reached 32.266 s median and 55.128 s p95 over 20, including three guidance deadline fallbacks with saved predictions. | Passed on measured workloads |
| NFR-05 | Held-out score and baseline | Original Devign F1 0.3668 and FPR 0.2590. Independent PrimeVul F1 0.0545 baseline and 0.0674 compact. Provisional F1 ≥ 0.70 remains unmet. | Unmet |
| NFR-06 | Five actual usability participants | Protocol, questionnaire and results template prepared. Participants pending. | Blocked |
| NFR-07 | Text and color states, accessible controls, confirmation | Both themes and narrow browser fixtures | Passed |
| NFR-08 | Loopback, isolated parser, request caps, no source execution, prompt boundaries | Local API and negatively tested boundaries. OS/tool hardening beyond the local trust model remains future work. | Passed for local scope |
| NFR-09 | Modular code and pinned dependencies | Clean Windows suite, dependency lock, scripts and architecture | Passed |
| NFR-10 | Labeled AI suggestion and failure states | Real explanation and prompt-comment review plus controlled failure tests. | Passed on reviewed cases |
| NFR-11 | Documented local configuration | Windows, Joern, PyG and Ollama Phi-3 Mini verified. | Passed |

Traceability uses FR, AT and NFR identifiers from the SRS. Each FR maps to the same-numbered story and backlog entry. The SRS's team Trello workflow and release sign-off remain outside autonomous verification. DECISIONS.md records the FastAPI, CodeXGLUE and local training choices.
