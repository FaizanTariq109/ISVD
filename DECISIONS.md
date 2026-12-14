# Technical decisions

## 15 December 2026 source-preserved evaluation

Keep declarations and function bodies intact in the research corpus. Bind shortcut diagnostics to explicitly recorded model input views and apply source transformations only after a syntax and lexical equivalence check. For the paired MegaVul mirror, derive fixing commits from public commit URLs and corroborate both code versions in eligible DiverseVul development projects. Preserve the sealed Big-Vul commitment. [V4 evidence](MODEL_RESEARCH_V4_REPORT.md)

## 14 December 2026 V3 experiment controls

The expanded, cold-control and synthetic-transfer fits share project-disjoint calibration and validation folds. The length-only control motivated a same-size training cohort with negative lexical lengths matched to the positives. The Juliet paired protocol now removes outer function linkage before clone screening. Keep historical Juliet V1 results and its declaration-only audit as evidence of the confound. The live hybrid remains the demonstration baseline while these research controls are evaluated. [V3 experiment protocol](MODEL_RESEARCH_V3_REPORT.md)

## 14 December 2026 grouped GPU research

The GPU workflow uses DiverseVul for train and validation, Big-Vul for an independently reserved cohort, Juliet for synthetic regression research and Devign as historical evidence. Grouping and clone checks occur before fitting. The same validation subset supports matched context-length and encoder trials. Only the published development offsets travel with the training code. Model changes wait for independent evidence and academic review. [Research report](MODEL_RESEARCH_V2_REPORT.md) · [Research model card](docs/MODEL_CARD_RESEARCH_V2.md)

## Hybrid detection follow-up

- Keep the original checkpoint threshold and feature input as a measured neural baseline. Export Joern dependency links separately. The matched motif probe checks their value without promoting an unverified checkpoint.
- Store each static diagnostic and the neural prediction individually. A supported native citation or a potential contract finding raises a review result even below the neural threshold. Missing core coverage without a finding is an incomplete result.
- Preserve legacy verdicts in the v2 history migration. Keep a private SQLite v1 rollback backup. Native code checks are local and require an unelevated user. A public or multi-tenant rollout needs a stronger isolation boundary.

## Release readiness follow-up

- Keep the accepted checkpoint as the loopback default. Preserve the compact GGNN as a local opt-in candidate. Its higher external F1 comes with more false alarms and lower ROC-AUC and average precision. Release quality remains open.
- Fit and select thresholds using grouped Devign train and validation data. Use the project-filtered PrimeVul subset for a single independent check of each frozen checkpoint. Any later tuning requires a fresh independent check.
- Commit the classification and pending guidance together. Bound guidance work separately and update only a pending report. Display uncalibrated scores, source excerpts and review hypotheses in distinct result elements.

## D1. Native Windows and local deployment

The reference machine has no WSL installation and system Java is 8. Use a project-local Temurin 21. Build a thin bridge against the official Joern C frontend and graph overlays from Maven Central. The all-language Windows ZIP is about 1.8 GB and unnecessary for the C-only workflow. CPU PyTorch is the reference profile on this 3 GiB Pascal system. Optional CUDA requires a suitable wheel and device. [Joern platform support](https://github.com/joernio/joern) · [Joern C frontend](https://central.sonatype.com/artifact/io.joern/c2cpg_3/4.0.707) · [PyTorch local setup](https://pytorch.org/get-started/locally/) · [PyG installation](https://pytorch-geometric.readthedocs.io/en/latest/notes/installation.html)

## D2. FastAPI and native browser UI

Replace the SRS's proposed Streamlit UI with FastAPI, HTML, CSS and JavaScript. This keeps server-authoritative scan state across polls, gives direct control of responsive and accessible controls from the Figma designs, and avoids a frontend build dependency. Serve the fixed files and API from the same loopback origin. [FastAPI file responses](https://fastapi.tiangolo.com/advanced/custom-response/)

## D3. Local explanation

Use the Ollama localhost API and phi3:mini with schema-constrained generation. Explanations are optional hypotheses, separate from the GGNN and stored only alongside completed results. [Model library](https://ollama.com/library/phi3) · [Structured outputs](https://docs.ollama.com/capabilities/structured-outputs)

The first real output review found a generated repair that used the size of a pointer as if it were the destination's writable length. The release schema keeps the grounded issue summary and copyable remediation guidance in text form. The reference design's code card remains covered by its labeled visual fixture. This keeps the SRS fix and copy actions while limiting the app to review guidance.

A long real function reached the local CPU explanation deadline during prompt processing. The explanation input now keeps the full function within a 2,000-byte budget and selects complete source lines with omission markers for longer functions. The UI discloses excerpt scope and validates quoted evidence against both the chosen context and the original. Classification continues to use the full validated source graph.

A sustained scan batch put the Windows host under memory pressure. The project Ollama server uses one loaded model and one parallel request. The app lets the model expire after one minute of idle time and requests unloading after every fourth explanation. JVM readiness uses a small initial heap and retries failed probes. Reports record latency with this profile, including the periodic model reloads.

## D4. Data, grouped split and static boundaries

Use the basic Google CodeXGLUE Devign distribution of FFmpeg and QEMU. It contains the same underlying task schema and published split counts as the SRS mirror, with smaller files and an explicit C-UDA tag. Ignore the supplied split assignments and recreate grouped folds. Preserve originals and keep all source, graphs and checkpoints local. Build on Joern AST and CFG, with Tree-sitter validating the submission before extraction. Mask preprocessor directives while preserving physical lines. This limits macro expansion and can reduce graph coverage for project-specific C. The optional Tree-sitter extractor is a statement-flow approximation with a distinct checkpoint schema. [Dataset card](https://huggingface.co/datasets/google/code_x_glue_cc_defect_detection) · [SRS dataset mirror](https://huggingface.co/datasets/DetectVul/devign)

## D5. Model and evaluation policy

Use learned kind and token embeddings, relation-specific transformations, a GRU update and mean/max graph pooling. The pilot and 4,096-function experiment selected by validation loss. Their validation curves showed that lower classification loss and higher F1 at the required operating point could select different epochs. For the full run, rank by validation F1 at validation FPR ≤ 0.25, then lower FPR and loss. Search thresholds on a fixed grid. Held-out measures follow freezing. Compare with a fixed static API checker and a training-prior baseline. Neither baseline runs in the app.

## D6. Workflow and release access

Track implementation through the local roadmap, progress and requirements matrix. The Trello plan and Product Owner sign-off require team participation. Keep the web service on loopback. A public deployment would need approved access control and isolation beyond the SRS's no-auth local release.
