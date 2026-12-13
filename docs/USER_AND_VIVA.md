# User manual, demo and viva

## Hybrid result review

The result shows the separate neural score and the combined review label. Under **Detection sources**, read each detector’s status, then select a finding’s line to jump to the source. An **Analyzer-reported** result is a static diagnostic. **Potential** identifies an unproved limit or conditional issue. An **Analysis incomplete** label means some core checks did not finish. For a viva, demonstrate a divisor with and without a zero check and explain why these paired regressions do not measure independent F1. Historical scans preserve the original neural verdict.

If Clang reports missing project types, add the relevant C declarations within the one-function input limit when you have them. The application shows the other available results and keeps the failed analyzer visible.

## Scan

Select **New scan**. Paste a single C function or select **Upload file** and choose a UTF-8 .c file. Use **Clear code** or remove the selected file to replace the draft. Select **Analyze code**. The stages display actual progress. **Cancel scan** stops supported operations and prevents a late result from being saved. A failed or cancelled scan retains the draft for review or retry.

Read the classification, risk score, threshold and model version as soon as the result opens. The score is an uncalibrated model signal. Local guidance for a flagged result can still be pending. Continue to another scan, reopen the result later or select **Stop guidance** to keep the prediction and stop the separate request. The suggestion and referenced excerpts are review aids. Copy the remediation text for review in context before applying changes.

Select **Scan history** to find or reopen saved classifications. Search by filename or scan ID and filter by classifier label. The delete dialog shows the selected record and lets you cancel. The light and dark theme control is in the workspace header. Select **Model** for checkpoint provenance, evaluation coverage and score limitations.

## Demonstrate

1. Run the health check and open the local workspace. Start Phi-3 Mini ahead of the demo. For a warm replay, use the [readiness report’s preload command](../FINAL_READINESS_REPORT.md#reproduce-on-the-reference-host).
2. Submit a blank draft to show validation. Then paste a supported C function and follow the actual analysis stages.
3. Upload a second demonstration file and open the preview before submitting. Show the immediate classification, pending guidance and saved history. If guidance arrives, inspect the excerpt and copy the suggestion.
4. Reopen the completed result from history. Search and filter, cancel deletion once, then confirm deletion for a disposable entry.
5. Show cancellation or a controlled analysis failure using a test instance or a known missing component. Show the retained draft. Use images labeled Visual fixture when discussing mockup coverage.
6. Open Model information. Explain the original Devign split, the independent PrimeVul subset, the different positive prevalence and the unmet F1 target.

## Usability acceptance protocol

Ask five participants to work independently. Give each participant these tasks in order:

1. Submit a supplied C function and correct one invalid draft.
2. Find the classification, threshold and model version. Explain what the returned score means.
3. Find the saved scan by filename, reopen it, and cancel the delete confirmation.

Record completion without assistance, time and feedback using participant numbers. Count a participant as successful when all three tasks are completed without help. The SRS target is at least four of five successes. Use the [expanded tasks, questionnaire and evidence sheet](USABILITY_STUDY.md) to collect results after the sessions.

## Viva prompts

| Question | Answer to explain |
| --- | --- |
| Why a graph? | AST encodes syntax hierarchy and CFG encodes possible control transfers. Typed and reverse edges carry different messages to the GRU updates. |
| What does the classifier learn? | Node kind and token embeddings plus edge-conditioned transformations. Mean and max pooling produce a function vector for binary classification. |
| How is leakage limited? | Group commits and detected clone families before splitting. Fit vocabularies and weights on training graphs only. Select checkpoint and threshold using validation. |
| How is the model validated? | Report held-out accuracy, precision, recall, F1, false-positive rate, false-negative rate, AUC, and confusion counts on the cached coverage. Discuss project overlap and exclusions. |
| What does the explanation prove? | Phi-3 Mini offers a possible issue and remediation, with excerpts verified against the submitted source. It does not reveal the learned classifier's reasoning. |
| What restricts analysis? | Single function, UTF-8 size bound, project-context loss, directive masking, unsupported constructs, imperfect labels and possible distribution shift. |
| What happens on failure? | Parser or GGNN failure yields a controlled terminal state. Explanation failure preserves the prediction. Database transactions and cancellation prevent partial or late publication. |
| What is the next validation step? | Conduct the five-person task study and obtain Product Owner review, using the implementation and test outcomes recorded in the overnight report. |
