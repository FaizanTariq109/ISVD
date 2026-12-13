# Local API

The default service is http://127.0.0.1:8765. Mutating routes require the header X-ISVD-Request with value 1 and accept browser requests from the same origin. JSON bodies use application/json. Upload bodies are raw UTF-8. Host validation and the launch script bind the local trust boundary.

| Method and route | Request | Successful response |
| --- | --- | --- |
| GET /api/health | — | Graph, model and explanation readiness, detection mode and configured static tools |
| GET /api/model | — | Active checkpoint metadata and digest-matched aggregate evaluations |
| POST /api/scans | JSON object with source string | 202, scan ID and initial stages |
| POST /api/uploads?filename=source.c | Raw source bytes | 202, scan ID and initial stages |
| GET /api/jobs/{id} | — | Current stages, `prediction_ready`, terminal status, stage timings and controlled message |
| POST /api/jobs/{id}/cancel | — | Current job status after cancellation request |
| GET /api/history | q, label and offset options | Up to 50 records, counts and filtered total |
| GET /api/history/{id} | — | Saved verdict, separate neural prediction, static evidence, source and guidance status |
| DELETE /api/history/{id} | JSON object with confirm set to true | Deletion result |

For a hybrid row, `flagged` is the review verdict. `model_flagged`, `score` and `threshold` are the separate neural fields and may be null. `detection.decision` is `static_confirmed`, `static_potential`, `model_only`, `no_detection`, or `partial`. `detection.analyzers`, `findings`, and `joern` carry coverage and evidence. Legacy rows have null `detection` and keep their original model-only label.

Invalid input returns 422, bodies above the transport limit return 413, conflicting classification attempts return 409 and unknown IDs return 404. Retry submits the retained draft as a fresh job. Once `prediction_ready` is true the history resource is available. The job may remain `running` while guidance is pending. Cancelling before save cancels the job. Stopping pending guidance leaves the saved prediction available with guidance status `cancelled`. Other guidance states are `not_requested`, `pending`, `available` and `unavailable`. The history filter accepts `all`, `flagged` and `unflagged`. IDs shown in the table are abbreviated for display and remain searchable.
