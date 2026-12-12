# ISVD development

Read the local master mandate and SRS when present. See ROADMAP, PROGRESS, DECISIONS and OVERNIGHT_REPORT for the resumable state and docs/REQUIREMENTS_TRACEABILITY.md for acceptance evidence. Work through the next executable milestone and record exact results.

- Work on development. Preserve history and references. Push only tested source and approved evidence to the authorized branch. Keep academic references, source corpora, scan data, credentials, tool binaries and model weights local.
- The SRS limits analysis to one C function with optional declarations and headers. Never compile or execute submissions. Use static graph extraction, local processing and bounded jobs, and keep submissions out of logs and remote services.
- Keep training and inference preprocessing identical. Separate train, validation and held-out groups before fitting. Record real metrics, hashes, dataset counts, exclusions and resource limits. A missing or incompatible checkpoint is an unavailable component.
- Use free resources and workspace-local installs. Avoid billing, privileged changes, public deployment changes and publishing private materials without explicit authorization.
- Update PROGRESS and OVERNIGHT_REPORT around long-running work. Keep safe resumable checkpoints and document deviations. Test the local workflow and commit coherent tested changes.
