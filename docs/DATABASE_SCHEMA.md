# AI EvalOps — Database Schema

PostgreSQL is the authoritative store for all application state, evaluation runs, versions, and audit logs. Every tenant-scoped table includes `workspace_id` for strict workspace isolation.

```mermaid
erDiagram
    users ||--o{ workspace_members : belongs
    workspaces ||--o{ workspace_members : has
    workspaces ||--o{ projects : contains
    workspaces ||--o{ provider_credentials : stores
    workspaces ||--o{ ai_models : registers
    projects ||--o{ datasets : owns
    datasets ||--o{ dataset_versions : versions
    dataset_versions ||--o{ dataset_samples : contains
    projects ||--o{ knowledge_bases : owns
    knowledge_bases ||--o{ documents : indexes
    documents ||--o{ document_chunks : splits
    projects ||--o{ evaluation_runs : executes
    evaluation_runs ||--o{ evaluation_results : produces
    evaluation_runs ||--o{ rag_evaluations : records
    evaluation_runs ||--o{ hallucination_results : records
    hallucination_results ||--o{ extracted_claims : extracts
    extracted_claims ||--o{ claim_evidence : links
    evaluation_runs ||--o{ judge_results : records
    evaluation_runs ||--o{ human_reviews : queues
    projects ||--o{ prompts : manages
    prompts ||--o{ prompt_versions : versions
    prompts ||--o{ prompt_test_cases : defines
    evaluation_runs ||--o{ prompt_test_runs : records
    projects ||--o{ evaluation_pipelines : defines
    evaluation_pipelines ||--o{ pipeline_steps : orders
    projects ||--o{ quality_gates : enforces
```
