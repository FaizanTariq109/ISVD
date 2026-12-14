# ISVD delivery

| Milestone | Exit evidence |
| --- | --- |
| P0 Audit and architecture | Verified tool inventory, reference review, graph and ML smokes, traceability |
| P1–P3 Dataset and graphs | Pinned data, leakage groups and exclusions, versioned AST/CFG cache and feature parity |
| P4–P5 Training and evaluation | GGNN and baseline, validation checkpoint and threshold, held-out metrics and reproducibility |
| P6 Explanation | Local Phi-3 Mini structured output and reviewed fallback behavior |
| P7 Backend | Bounded scan lifecycle, SQLite transactions and history management |
| P8 Frontend | Ten reference states, keyboard controls, both themes and responsive layout |
| P9–P10 QA | Real pipeline, fault paths, browser flows, timings and traceability |
| P11 Delivery | Local setup and deployment evidence, research documentation, demo and viva |

The readiness follow-up includes a validation-selected candidate, a separate project-filtered evaluation and a documented asynchronous workflow. P11 remains open for the model quality gate, actual usability sessions, Product Owner sign-off and any authorized public deployment. See [Final readiness](FINAL_READINESS_REPORT.md) for evidence and exact next actions.

The V2 GPU research milestone acquired three pinned corpora, ran grouped validation on Colab and reserved the independent Big-Vul cohort. Experimental model promotion remains open. [V2 evidence and status](MODEL_RESEARCH_V2_REPORT.md)
