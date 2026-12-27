"""Example: Integrating a RAG application with AI EvalOps SDK."""
from evalops_sdk import EvalOpsClient

client = EvalOpsClient(
    base_url="http://localhost:8000/api/v1",
    api_key="evops_your_api_key_here",
    workspace_id="your_workspace_id",
)

rag_res = client.evaluate_rag(
    project_id="your_project_id",
    question="How does AI EvalOps isolate workspaces?",
    generated_answer="AI EvalOps isolates workspaces in PostgreSQL, Qdrant, and local storage.",
    retrieved_contexts=["All tenant resources filter by workspace_id in PostgreSQL and Qdrant."],
)
print("RAG Run ID:", rag_res["run_id"])
