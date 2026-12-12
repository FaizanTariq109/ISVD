# Architecture and data flow

~~~mermaid
flowchart LR
    Browser["Browser · paste/upload, stages, result, history"]
    API["FastAPI · loopback and request limits"]
    Validator["Tree-sitter · UTF-8 C function validation"]
    Worker["Single scan worker · status and cancel"]
    Joern["Joern C frontend · private AST and CFG"]
    Features["PyG · kind/token IDs and relation types"]
    GGNN["CPU GGNN · score and threshold"]
    Phi["Ollama Phi-3 Mini · optional structured suggestion"]
    Store[("SQLite · completed scans")]
    Browser --> API --> Validator --> Worker --> Joern --> Features --> GGNN
    GGNN -- "Flagged" --> Phi --> Worker
    GGNN -- "Below threshold" --> Worker
    Worker --> Store
    API --> Store
    API --> Browser
~~~

The submitted file is decoded, size-checked and syntactically parsed before scheduling. The source lives in an isolated, randomly named directory during Joern extraction. The worker uses the same directive masking, graph schema and feature encoder as training. Joern never compiles or runs the submitted function. A dedicated JVM has a 1.5 GiB heap cap and four active processors. Cancellation kills the Joern child or closes the in-flight local explanation request. In-process model inference checks cancellation before publication. Only one worker owns a scan. Result commit and cancellation share a lock.

Model artifact metadata carries graph schema, architecture, feature vocabularies, model threshold, version and SHA-256. Inference validates metadata and loads audited safetensors on CPU. Missing or incompatible weights yield an explicit unavailable state.

Phi-3 Mini receives the flagged source and score as JSON data with two defensive in-context examples. The local service uses the complete source within a 2,000-byte context budget and selected complete lines for longer functions. The UI identifies excerpt-based reports. The output schema constrains the model to source quotes that map to individual lines, and the service checks the quotes against the context and original source. The UI offers copyable remediation guidance. The binary prediction persists even when explanation fails.

## Database

~~~mermaid
erDiagram
    MODEL ||--o{ PREDICTION : defines
    SCAN ||--|| PREDICTION : owns
    PREDICTION ||--o| REPORT : may_have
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
~~~

Schema version is tracked in PRAGMA user_version. Foreign keys and secure_delete are enabled per connection. Parameterized SQL handles queries. Deletion cascades from scan to prediction and report. Model metadata remains available for provenance. Filesystem backups and other copies are governed by the operating system.
