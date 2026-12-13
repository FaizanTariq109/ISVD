# Architecture and data flow

~~~mermaid
flowchart LR
    Browser["Browser · paste/upload, stages, result, history"]
    API["FastAPI · loopback and request limits"]
    Validator["Tree-sitter · UTF-8 C function validation"]
    Worker["Single classification worker · status and cancel"]
    Joern["Joern C frontend · private AST and CFG"]
    Features["PyG · kind/token IDs and relation types"]
    GGNN["CPU GGNN · score and threshold"]
    Static["Cppcheck, Clang and source contracts · findings"]
    Policy["Hybrid review policy · separate outputs"]
    Phi["Bounded guidance worker · local Ollama Phi-3 Mini"]
    Store[("SQLite · classification and guidance status")]
    Browser --> API --> Validator --> Worker --> Joern --> Features --> GGNN
    GGNN --> Policy
    Worker --> Static --> Policy
    Joern -- "Reaching definitions and control dependencies" --> Policy
    Policy --> Store
    Store -- "Saved flagged result" --> Phi
    Phi -- "Grounded guidance or terminal status" --> Store
    API --> Store
    API --> Browser
~~~

The submitted file is decoded, size-checked and syntactically parsed before scheduling. The source lives in a randomly named directory during Joern extraction. The worker uses the same directive masking, graph schema and feature encoder as training. Joern parses submitted functions without compiling or running them. A dedicated JVM has a 1.5 GiB heap cap and four active processors. Cancellation kills the Joern child or closes the in-flight local explanation request. Result commit and cancellation share a lock. The browser switches to the result as soon as `prediction_ready` is set after SQLite commits. A separate worker allows one active and one waiting guidance request. A full queue, timeout, stop, or restart gives guidance its own terminal state and preserves the prediction.

Model metadata carries the graph schema, architecture, feature vocabularies, model threshold, version and SHA-256. Inference validates metadata and loads safetensors on CPU. Missing or incompatible weights yield an explicit unavailable state. The Model information page matches aggregate evaluation files to the loaded version and digest.

Phi-3 Mini receives the flagged source and score as JSON data with two defensive in-context examples. The local service uses the complete source within a 1,400-byte context budget and selected complete lines for longer functions. The UI identifies excerpt-based reports. The output schema constrains the model to source quotes that map to individual lines, and the service checks the quotes against the context and original source. The UI offers copyable remediation guidance. The binary prediction persists even when explanation fails.

## Database

~~~mermaid
erDiagram
    MODEL ||--o{ PREDICTION : defines
    SCAN ||--o| PREDICTION : may_have
    SCAN ||--o| DETECTION : may_have
    SCAN ||--o| REPORT : may_have
    MODEL {
        text version PK
        text schema
        text sha256
    }
    SCAN {
        text id PK
        text filename
        text function_name
        text source
        text started
    }
    PREDICTION {
        text scan_id PK,FK
        int flagged
        real score
        real threshold
        real inference_ms
        text model_version FK
    }
    REPORT {
        text scan_id PK,FK
        text payload
    }
    DETECTION {
        text scan_id PK,FK
        int flagged
        text payload
    }
~~~

The v2 migration preserves scans, model predictions and reports. It adds a detection record and permits a static result without a usable neural prediction. Foreign keys and secure_delete are enabled per connection. Deletion cascades through detection, prediction and report. Model metadata remains available for provenance.

Native analyzers receive directive-masked source in disposable workspaces and run under an unelevated account with fixed arguments, deadlines, output limits and RSS monitoring. Joern exports bounded auxiliary links without altering the original GGNN feature input. Static findings can publish if core components fail. Phi-3 Mini uses selected static findings with nearby lines when available, and the grounding check restricts its evidence to reported source lines. See [Hybrid detection](../HYBRID_DETECTION_REPORT.md).
