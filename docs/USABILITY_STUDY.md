# Five-person usability study

**Status**. The protocol and recording sheet are ready. Recruitment, sessions and analysis are pending.

Recruit five consenting participants who can read basic C and did not build the interface. Schedule individual 15 to 25 minute sessions. Explain the purpose, that participation is voluntary, and that participants may stop or skip an item. Use an isolated local history file for each session, fixed benign and defensive teaching examples, and the same recorded app version. Ask participants to think aloud. Give help only when requested or when the time bound is reached and record the intervention. Keep participant codes and notes separately from contact information.

| Task | Observable completion | Record |
| --- | --- | --- |
| Start a scan with pasted code | Visible result with the expected filename and checkpoint | Time, success, assistance |
| Recover from invalid input, then upload a provided C file | Validation understood and correct file analyzed | Time, retries, assistance |
| Interpret the classifier score and the guidance state | Correct description of threshold and uncertainty | Time and participant wording |
| Find a provided record by name and filter | Correct record reopened | Time, search/filter use |
| Cancel one deletion and confirm a second | First record retained and second removed | Time, unintended actions |
| Locate the Model information page | Participant can find measured F1 and one stated limitation | Time and interpretation |

After all tasks, ask the participant to rate each statement from 1 (strongly disagree) to 5 (strongly agree).

1. I could tell how to submit C source.
2. I understood what the score and threshold indicate.
3. I understood when guidance was pending, available, or unavailable.
4. Search, filtering and deletion behaved as I expected.
5. Text, controls and status indicators were easy to read.
6. I could describe a limitation of the system after using it.

Ask what caused the most hesitation and what one change would help. Track completion as independent, assisted, or incomplete. Summarize raw completion counts and median times by task, questionnaire medians with ranges, and recurring issues from anonymized notes. Mark missing responses explicitly. Report the small convenience sample as a limitation.

For the SRS gate, include the three core task groups from the user guide. A participant counts as successful only when they independently submit and correct an input, interpret the classification and threshold, and find and reopen a scan and cancel deletion. Record the number who meet all three groups. The SRS asks for at least four of five successes.

| Participant code | T1 | T2 | T3 | T4 | T5 | T6 | Ratings 1–6 | Observations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| P01 | | | | | | | | |
| P02 | | | | | | | | |
| P03 | | | | | | | | |
| P04 | | | | | | | | |
| P05 | | | | | | | | |
