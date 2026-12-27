"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, BookOpen, Play, Upload } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/store/auth-store";

interface KBItem {
  id: string;
  name: string;
  embedding_model: string;
}

interface RAGMetric {
  name: string;
  value: number | null;
  measurement_type: string;
  explanation?: string;
}

export default function RAGStudioPage() {
  const { accessToken, workspaceId, projectId } = useAuthStore();
  const qc = useQueryClient();

  const [kbName, setKbName] = useState("");
  const [selectedKb, setSelectedKb] = useState("");
  const [question, setQuestion] = useState("What databases does AI EvalOps use?");
  const [answer, setAnswer] = useState("AI EvalOps uses PostgreSQL, Redis, and Qdrant.");
  const [contextsText, setContextsText] = useState(
    "AI EvalOps uses PostgreSQL as authoritative state, Redis for queues, and Qdrant for vector search."
  );
  const [reference, setReference] = useState("");
  const [result, setResult] = useState<{ run_id: string; output: { overall_score: number | null; metrics: RAGMetric[]; warnings: string[] } } | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const { data: kbs } = useQuery({
    queryKey: ["kbs", workspaceId],
    queryFn: () =>
      apiFetch<KBItem[]>(`/workspaces/${workspaceId}/knowledge-bases`, {
        token: accessToken,
      }),
    enabled: !!accessToken && !!workspaceId,
  });

  const createKb = useMutation({
    mutationFn: () =>
      apiFetch<KBItem>(`/workspaces/${workspaceId}/knowledge-bases`, {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          project_id: projectId,
          name: kbName,
          embedding_model: "nomic-embed-text",
        }),
      }),
    onSuccess: (created) => {
      setKbName("");
      setSelectedKb(created.id);
      qc.invalidateQueries({ queryKey: ["kbs", workspaceId] });
      setStatusMsg(`Knowledge base "${created.name}" created.`);
    },
  });

  const handleUploadDoc = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !selectedKb) return;
    const fd = new FormData();
    fd.append("file", file);
    const res = await apiFetch<{ filename: string; chunk_count: number }>(
      `/workspaces/${workspaceId}/knowledge-bases/${selectedKb}/documents`,
      { method: "POST", token: accessToken, body: fd }
    );
    setStatusMsg(`Indexed ${res.filename} (${res.chunk_count} chunks).`);
  };

  const runRag = useMutation({
    mutationFn: () =>
      apiFetch<{ run_id: string; output: { overall_score: number | null; metrics: RAGMetric[]; warnings: string[] } }>(
        `/workspaces/${workspaceId}/evaluations/rag`,
        {
          method: "POST",
          token: accessToken,
          body: JSON.stringify({
            project_id: projectId,
            knowledge_base_id: selectedKb || null,
            question,
            generated_answer: answer,
            retrieved_contexts: contextsText
              .split("\n---\n")
              .map((s) => s.trim())
              .filter(Boolean),
            reference_answer: reference.trim() || null,
            model_id: "llama3.1:8b",
          }),
        }
      ),
    onSuccess: (data) => setResult(data),
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold">
            <BookOpen className="h-5 w-5 text-accent" />
            RAG Evaluation Studio
          </h1>
          <p className="text-xs text-muted">
            Ingest documents, retrieve chunks, and measure faithfulness, answer relevance, context precision, and recall.
          </p>
        </div>

        {/* Interactive RAG Pipeline Visualization */}
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-surface p-3 text-xs">
          {["1. Document Ingestion", "2. Chunking & Embeddings", "3. Hybrid Retrieval", "4. Answer Generation", "5. RAGAS / IR Metrics"].map(
            (step, idx, arr) => (
              <React.Fragment key={step}>
                <span className="rounded-md border border-border bg-background px-2.5 py-1 font-medium">
                  {step}
                </span>
                {idx < arr.length - 1 && <ArrowRight className="h-3.5 w-3.5 text-muted" />}
              </React.Fragment>
            )
          )}
        </div>

        {statusMsg && (
          <div className="rounded-md border border-accent/40 bg-accent/10 px-3 py-2 text-xs text-accent">
            {statusMsg}
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          {/* Knowledge Base & Ingestion */}
          <div className="space-y-4 rounded-lg border border-border bg-surface p-4">
            <h2 className="text-sm font-semibold">Knowledge Base</h2>
            <div className="flex gap-2">
              <input
                value={kbName}
                onChange={(e) => setKbName(e.target.value)}
                placeholder="New KB name..."
                className="flex-1 rounded-md border border-border bg-background px-2.5 py-1.5 text-xs"
              />
              <button
                onClick={() => kbName && projectId && createKb.mutate()}
                disabled={!kbName || !projectId}
                className="rounded-md bg-accent px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
              >
                Create
              </button>
            </div>

            <select
              value={selectedKb}
              onChange={(e) => setSelectedKb(e.target.value)}
              className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-xs"
            >
              <option value="">Select knowledge base (optional)</option>
              {(kbs || []).map((kb) => (
                <option key={kb.id} value={kb.id}>
                  {kb.name} ({kb.embedding_model})
                </option>
              ))}
            </select>

            {selectedKb && (
              <label className="flex cursor-pointer items-center justify-center gap-2 rounded-md border border-dashed border-border bg-background p-3 text-xs text-muted hover:text-foreground">
                <Upload className="h-4 w-4" />
                <span>Upload PDF, DOCX, MD, TXT, CSV, or JSON</span>
                <input type="file" className="hidden" onChange={handleUploadDoc} />
              </label>
            )}
          </div>

          {/* Evaluation Form */}
          <div className="space-y-3 rounded-lg border border-border bg-surface p-4 lg:col-span-2">
            <h2 className="text-sm font-semibold">Evaluate RAG Response</h2>
            <div>
              <label className="mb-1 block text-xs text-muted">Question</label>
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted">
                Retrieved Contexts (separate chunks with <code>---</code> on its own line)
              </label>
              <textarea
                rows={3}
                value={contextsText}
                onChange={(e) => setContextsText(e.target.value)}
                className="w-full rounded-md border border-border bg-background px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted">Generated Answer</label>
              <textarea
                rows={2}
                value={answer}
                onChange={(e) => setAnswer(e.target.value)}
                className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-muted">
                Reference Answer (optional — required for Context Recall & Answer Correctness)
              </label>
              <input
                value={reference}
                onChange={(e) => setReference(e.target.value)}
                placeholder="Leave blank if unavailable"
                className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
              />
            </div>
            <button
              onClick={() => runRag.mutate()}
              disabled={runRag.isPending || !projectId}
              className="inline-flex items-center gap-2 rounded-md bg-accent px-4 py-2 text-xs font-medium text-white hover:bg-accent/90 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {runRag.isPending ? "Evaluating..." : "Run RAG Evaluation"}
            </button>
          </div>
        </div>

        {/* Results */}
        {result && (
          <div className="rounded-lg border border-border bg-surface p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold">Evaluation Results (Run {result.run_id.slice(0, 8)})</h2>
              <span className="rounded bg-accent/15 px-2 py-0.5 text-xs font-medium text-accent">
                Overall: {result.output.overall_score ?? "N/A"}
              </span>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {result.output.metrics.map((m) => (
                <div key={m.name} className="rounded-md border border-border bg-background p-3">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium">{m.name}</span>
                    <span className="rounded bg-surface px-1.5 py-0.5 text-[10px] uppercase text-muted">
                      {m.measurement_type}
                    </span>
                  </div>
                  <div className="mt-1 text-lg font-semibold">
                    {m.value !== null ? m.value : "Unavailable"}
                  </div>
                  {m.explanation && (
                    <p className="mt-1 text-[11px] text-muted">{m.explanation}</p>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
