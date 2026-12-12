# Requirements traceability

The implementation references SRS v1.0. Test status reflects current observed evidence. See reports/TESTING.md and OVERNIGHT_REPORT.md for execution details.

| SRS ID | Implementation | Acceptance evidence | Status |
| --- | --- | --- | --- |
| FR-01 / AT-01 | Paste and clear in app/static | Browser P01 and clear test | Passed |
| FR-02 / AT-02 | Raw UTF-8 upload and remove in app/main.py and app/static | Browser P02 and REST tests | Passed |
| FR-03 / AT-03 | Source validation in src/isvd/source.py | Empty, encoding, exact boundary, oversized, syntax and function count tests | Passed |
| FR-04 / AT-04 | Joern bridge and shared features in joern/ and src/isvd | Real Joern smoke and PyG integration | Passed |
| FR-05 / AT-05 | GGNN and safetensors in src/isvd/model.py, training/ and evaluation/ | Real pilot and intermediate weights and inference. Final held-out run pending. | Partial |
| FR-06 / AT-06 | Result and score view in app/static | Both labels, score semantics and provenance in browser fixtures | Passed |
| FR-07 / AT-07 | Local ICL, schema and grounding in src/isvd/explanation.py | Mocked success and failure passed. The local model is downloading. | Partial |
| FR-08 / AT-08 | Fix guidance and copy in app/static | Fixture and validation tests passed. Live explanation pending. | Partial |
| FR-09 / AT-09 | SQLite persistence and history | Transaction, reload and browser P07–P08 | Passed |
| FR-10 / AT-10 | Search, label filter and reopen | REST and browser tests | Passed |
| FR-11 / AT-11 | Explicit deletion and cascade | Rollback, cascade and browser confirmation/cancel | Passed |
| FR-12 / AT-12 | Polling, work states, cancellation and retry | Timeout fixture, missing-model test, real job API semantics, browser P04/P10 | Passed |
| NFR-01 | Typed input, graph, model and timeout failures | Unit, API and browser tests | Passed |
| NFR-02 | Foreign keys, transactions, delete cascade | SQLite test with rollback and table assertions | Passed |
| NFR-03 | Deterministic eval-mode score | Inference parity test with actual safetensors | Passed |
| NFR-04 | 64 KiB bound, timeouts and latency | Bound and timeout tested. Twenty-example end-to-end timings pending. | Partial |
| NFR-05 | Held-out score and baseline | Test partition held out. Provisional F1 and FPR goals require measurement. | Partial |
| NFR-06 | Five actual usability participants | Task protocol in the user and viva guide. Participants pending. | Blocked |
| NFR-07 | Text and color states, accessible controls, confirmation | Both themes and narrow browser fixtures | Passed |
| NFR-08 | Loopback, isolated parser, request caps, no source execution, prompt boundaries | Local API and negatively tested boundaries. OS/tool hardening beyond the local trust model remains future work. | Passed for local scope |
| NFR-09 | Modular code and pinned dependencies | Setup, architecture and clean-environment verification | Partial |
| NFR-10 | Labeled AI suggestion and failure states | Schema tests and browser fixtures. Real LLM quality review pending. | Partial |
| NFR-11 | Documented local configuration | Windows components and launch verified. Phi-3 Mini live check pending. | Partial |

Traceability uses FR, AT and NFR identifiers from the SRS. Each FR maps to the same-numbered story and backlog entry. The SRS's team Trello workflow and release sign-off remain outside autonomous verification. DECISIONS.md records the FastAPI, CodeXGLUE and local training choices.
