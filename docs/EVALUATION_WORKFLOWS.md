# AI EvalOps — Evaluation & Security Workflows

## 1. RAG Evaluation Workflow
```mermaid
flowchart LR
    Doc["Source Docs (PDF/DOCX/MD/CSV/JSON)"] --> Val["Validate & SHA-256"]
    Val --> Chunk["Chunking (size, overlap)"]
    Chunk --> Emb["Embeddings (Ollama / SentenceTransformers)"]
    Emb --> Qdrant[("Qdrant Vector Store")]
    Q["User Query"] --> Ret["Semantic / Keyword / Hybrid Retrieval"]
    Qdrant --> Ret
    Ret --> Metrics["Faithfulness, Relevance, Precision, Recall, IR Metrics"]
```

## 2. Hallucination Detection Workflow
```mermaid
flowchart LR
    Resp["AI Response"] --> Extract["Atomic Claim Extractor"]
    Extract --> Class{"Claim Type"}
    Class -->|"Opinion / Rec / Non-Verifiable"| NV["Not Verifiable"]
    Class -->|"Factual"| Ev["Evidence Retrieval (Qdrant / Passages)"]
    Ev --> Verify["NLI / Polarity & Overlap Verification"]
    Verify --> Verdict["Supported / Contradicted / Unsupported / Uncertain"]
    Verdict --> HITL["Optional Human Review Queue"]
```

## 3. LLM-as-a-Judge Workflow
```mermaid
flowchart LR
    Input["Question + Untrusted Response(s)"] --> Wrap["Wrap in UNTRUSTED_RESPONSE Delimiters"]
    Wrap --> Order["Optional Randomize Pairwise Order"]
    Order --> Judges["Single / Multi-Judge Models (LiteLLM / Ollama)"]
    Judges --> Parse["JSON Schema Validation & Bounded Retries"]
    Parse --> Agg["Weighted Rubric Aggregation & Disagreement"]
```

## 4. Prompt Testing & CI/CD Quality Gate Workflow
```mermaid
flowchart LR
    Editor["Monaco Prompt Editor"] --> Sandbox["Sandboxed Jinja2 Renderer"]
    Sandbox --> Cases["Test Cases & Assertions"]
    Cases --> Run["PromptTestRunner"]
    Run --> Reg["Baseline Regression Detector"]
    Reg --> Gate{"Quality Gate"}
    Gate -->|"Pass"| Ok["Exit 0"]
    Gate -->|"Fail / Insufficient Data"| Fail["Exit 1 (Block Merge)"]
```

## 5. Authentication & Workspace Isolation Workflow
```mermaid
sequenceDiagram
    participant C as Client / SDK
    participant API as FastAPI Auth
    participant DB as PostgreSQL
    C->>API: POST /auth/login (Argon2 verified)
    API->>DB: Store hashed RefreshToken
    API-->>C: JWT Access Token + Refresh Token
    C->>API: GET /workspaces/{id}/... (Bearer JWT or X-API-Key)
    API->>DB: Verify WorkspaceMember / ApiKey workspace_id
    API-->>C: Workspace-isolated response
```
