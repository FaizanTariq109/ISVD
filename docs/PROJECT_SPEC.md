# ISVD project specification

ISVD analyzes one C function from pasted UTF-8 text or a UTF-8 .c file up to 64 KiB. Headers and declarations may accompany the function. The intended users are developers and security reviewers triaging code.

The workflow validates source, extracts AST and CFG, classifies with a versioned graph model, optionally explains a flagged result with local Phi-3 Mini, persists completed results, and displays model provenance and limitations. A classifier score is a sigmoid model output. A below-threshold result reads “No vulnerability detected”. Explanation and remediation are reviewable suggestions. Search by scan ID or filename, filter by result, reopen results, and confirm deletion. Progress follows actual stages. Failure and cancellation do not publish a completed prediction. Retry retains the draft.

Detection goals are F1 of at least 0.70 and FPR of at most 0.25 on held-out data, compared with a same-function static-analysis baseline. Warm latency targets are 15 seconds for classification and 60 seconds for flagged scans across at least 20 examples. User testing requires five actual participants, of whom at least four should complete the submission, result and history tasks unaided. Final release requires Product Owner review.

| Figma | Screen |
| --- | --- |
| P01 / P02 / P03 | Paste, upload and input error |
| P04 / P10 | Processing and failed analysis |
| P05 / P06 | Flagged and below-threshold result |
| P07 / P08 / P09 | History, empty history and confirmed delete |
