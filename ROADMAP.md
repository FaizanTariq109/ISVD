# ISVD delivery

## FYP 1 research and FYP 2 preparation

| Research thread | Current evidence | Next comparison |
| --- | --- | --- |
| Real-world data and calibration | 14,319 grouped training functions and separate calibration and validation projects. The Big-Vul reservation stays sealed. | Add independently verified positive support and compare prevalence-sensitive calibration on the same frozen development folds. |
| Neural training | Actual T4 fine-tuning of two base encoders in V2 and the expanded V3 learning run. | Complete matched objective, context and adapter comparisons. Consider the pinned C-aware CodeT5+ or VulBERTa backbone after artifact provenance checks. |
| Paired learning | Template-separated Juliet and 65 real training pairs whose before and after versions already exist in one approved fold. | Measure synthetic transfer and real paired ranking with more project-disjoint validation pairs. |
| Graphs and project context | Frozen GGNN, matched dependency study and static-analysis coverage. | Compare statement-level edge-aware graphs at common coverage. Recover genuine project compilation metadata for a separate research workflow. |
| Checkpoint durability | Per-file SHA-256 and atomic verified checkpoint mirror. | Prove provider-to-workstation recovery or use an approved persistent private directory for active training. |

FYP 2 remains the appropriate stage for usability participation, academic approval, Product Owner sign-off and final acceptance. [V3 research report](MODEL_RESEARCH_V3_REPORT.md)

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
