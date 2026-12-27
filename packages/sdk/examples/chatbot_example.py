"""Example: Integrating a Chatbot application with AI EvalOps SDK."""
from evalops_sdk import EvalOpsClient

client = EvalOpsClient(
    base_url="http://localhost:8000/api/v1",
    api_key="evops_your_api_key_here",
    workspace_id="your_workspace_id",
)

# 1. Check for hallucinations in chatbot response
hallucination_report = client.check_hallucinations(
    project_id="your_project_id",
    response_text="AI EvalOps uses PostgreSQL and supports Ollama.",
    source_passages=[{"passage": "AI EvalOps uses PostgreSQL and supports local Ollama models."}],
)
print("Hallucination check:", hallucination_report["output"]["overall_score"])
