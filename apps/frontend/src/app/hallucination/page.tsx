"use client";

import React, { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Play, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/store/auth-store";

interface ClaimItem {
  claim_index: number;
  claim_text: string;
  claim_type: string;
  verdict: string;
  verification_method: string;
  confidence: number | null;
  explanation: string;
  supporting_evidence: { passage: string; source_document?: string }[];
  contradictory_evidence: { passage: string; source_document?: string }[];
}

const VERDICT_COLORS: Record<string, string> = {
  supported: "border-emerald-500/40 bg-emerald-500/10 text-emerald-400",
  contradicted: "border-red-500/40 bg-red-500/10 text-red-400",
  unsupported: "border-amber-500/40 bg-amber-500/10 text-amber-400",
  uncertain: "border-yellow-500/40 bg-yellow-500/10 text-yellow-300",
  not_verifiable: "border-slate-500/40 bg-slate-500/10 text-slate-400",
};

export default function HallucinationPage() {
  const { accessToken, workspaceId, projectId } = useAuthStore();
  const [responseText, setResponseText] = useState(
    "PostgreSQL is the authoritative database. Qdrant is not used for vector storage. Mars has three purple moons."
  );
  const [sourceText, setSourceText] = useState(
    "PostgreSQL is the authoritative database for AI EvalOps.\nQdrant is used for vector storage and semantic retrieval."
  );
  const [result, setResult] = useState<{
    run_id: string;
    output: { overall_score: number | null; artifacts: { claims: ClaimItem[] } };
  } | null>(null);

  const runCheck = useMutation({
    mutationFn: () =>
      apiFetch<{
        run_id: string;
        output: { overall_score: number | null; artifacts: { claims: ClaimItem[] } };
      }>(`/workspaces/${workspaceId}/evaluations/hallucination`, {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          project_id: projectId,
          response_text: responseText,
          source_passages: sourceText
            .split("\n")
            .map((s) => s.trim())
            .filter(Boolean)
            .map((passage) => ({ passage, source_document: "user_source" })),
          model_id: "llama3.1:8b",
        }),
      }),
    onSuccess: (data) => setResult(data),
  });

  const sendToReview = async (claim: ClaimItem) => {
    if (!result) return;
    await apiFetch(`/workspaces/${workspaceId}/reviews`, {
      method: "POST",
      token: accessToken,
      body: JSON.stringify({
        evaluation_run_id: result.run_id,
        target_type: "claim",
        target_id: String(claim.claim_index),
        original_verdict: claim.verdict,
      }),
    });
    alert(`Claim #${claim.claim_index + 1} queued for human review.`);
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold">
            <ShieldAlert className="h-5 w-5 text-accent" />
            LLM Hallucination Detector
          </h1>
          <p className="text-xs text-muted">
            Extract atomic claims, verify against trusted source passages, and inspect color-coded verdicts.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="space-y-2 rounded-lg border border-border bg-surface p-4">
            <label className="block text-xs font-semibold">AI-Generated Response</label>
            <textarea
              rows={5}
              value={responseText}
              onChange={(e) => setResponseText(e.target.value)}
              className="w-full rounded-md border border-border bg-background p-3 text-sm"
            />
          </div>
          <div className="space-y-2 rounded-lg border border-border bg-surface p-4">
            <label className="block text-xs font-semibold">Trusted Source Passages (one per line)</label>
            <textarea
              rows={5}
              value={sourceText}
              onChange={(e) => setSourceText(e.target.value)}
              className="w-full rounded-md border border-border bg-background p-3 text-sm"
            />
          </div>
        </div>

        <button
          onClick={() => runCheck.mutate()}
          disabled={runCheck.isPending || !projectId}
          className="inline-flex items-center gap-2 rounded-md bg-accent px-4 py-2 text-xs font-medium text-white hover:bg-accent/90 disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5" />
          {runCheck.isPending ? "Verifying Claims..." : "Detect Hallucinations"}
        </button>

        {result && (
          <div className="space-y-4 rounded-lg border border-border bg-surface p-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">Claim Verification Breakdown</h2>
              <span className="rounded bg-accent/15 px-2 py-0.5 text-xs font-medium text-accent">
                Groundedness Score: {result.output.overall_score ?? "N/A"}
              </span>
            </div>
            <div className="space-y-3">
              {result.output.artifacts.claims.map((c) => (
                <div
                  key={c.claim_index}
                  className={`rounded-md border p-3 ${VERDICT_COLORS[c.verdict] || "border-border"}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold uppercase">
                      {c.verdict} · {c.claim_type}
                    </span>
                    <button
                      onClick={() => sendToReview(c)}
                      className="rounded border border-current px-2 py-0.5 text-[11px] hover:opacity-80"
                    >
                      Flag for Human Review
                    </button>
                  </div>
                  <p className="mt-1 text-sm text-foreground">{c.claim_text}</p>
                  <p className="mt-1 text-xs opacity-80">{c.explanation}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
