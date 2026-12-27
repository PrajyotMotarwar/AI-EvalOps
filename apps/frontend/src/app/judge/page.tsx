"use client";

import React, { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Play, Scale } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/store/auth-store";

export default function JudgeStudioPage() {
  const { accessToken, workspaceId, projectId } = useAuthStore();
  const [mode, setMode] = useState<"pointwise" | "pairwise">("pointwise");
  const [judgeProvider, setJudgeProvider] = useState<"ollama" | "deterministic_test">("ollama");
  const [judgeModel, setJudgeModel] = useState("llama3.1:8b");
  const [question, setQuestion] = useState("Explain why workspace isolation matters in multi-tenant AI platforms.");
  const [responseA, setResponseA] = useState(
    "Workspace isolation ensures each tenant's datasets, documents, and credentials remain strictly separated."
  );
  const [responseB, setResponseB] = useState("It keeps data safe.");
  const [checkBias, setCheckBias] = useState(false);
  const [result, setResult] = useState<{
    run_id: string;
    output: {
      overall_score: number | null;
      artifacts: {
        position_bias_detected: boolean | null;
        criterion_means: Record<string, number>;
        judge_outputs: { judge_model: string; winner?: string; explanation: string }[];
      };
    };
  } | null>(null);

  const runJudge = useMutation({
    mutationFn: () =>
      apiFetch<NonNullable<typeof result>>(`/workspaces/${workspaceId}/evaluations/judge`, {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          project_id: projectId,
          mode,
          question,
          response_a: responseA,
          response_b: mode === "pairwise" ? responseB : null,
          judge_provider: judgeProvider,
          judge_model: judgeProvider === "ollama" ? judgeModel : "judge-det-v1",
          check_position_bias: checkBias,
        }),
      }),
    onSuccess: (data) => setResult(data),
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold">
            <Scale className="h-5 w-5 text-accent" />
            LLM-as-a-Judge Studio
          </h1>
          <p className="text-xs text-muted">
            Evaluate responses using configurable rubrics, prompt-injection-resistant delimiters, and bias checks.
          </p>
        </div>

        <div className="space-y-4 rounded-lg border border-border bg-surface p-4">
          <div className="flex flex-wrap items-center gap-4">
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value as "pointwise" | "pairwise")}
              className="rounded-md border border-border bg-background px-3 py-1.5 text-xs font-medium"
            >
              <option value="pointwise">Pointwise Evaluation</option>
              <option value="pairwise">Pairwise Comparison</option>
            </select>
            <select
              value={judgeProvider}
              onChange={(e) => setJudgeProvider(e.target.value as "ollama" | "deterministic_test")}
              className="rounded-md border border-border bg-background px-3 py-1.5 text-xs font-medium"
            >
              <option value="ollama">Ollama (Local)</option>
              <option value="deterministic_test">Deterministic Test</option>
            </select>
            {judgeProvider === "ollama" && (
              <input
                value={judgeModel}
                onChange={(e) => setJudgeModel(e.target.value)}
                placeholder="llama3.1:8b"
                className="rounded-md border border-border bg-background px-3 py-1.5 text-xs"
              />
            )}
            {mode === "pairwise" && (
              <label className="flex items-center gap-2 text-xs text-muted">
                <input
                  type="checkbox"
                  checked={checkBias}
                  onChange={(e) => setCheckBias(e.target.checked)}
                />
                Test Position Bias (Order Reversal)
              </label>
            )}
          </div>

          <div>
            <label className="mb-1 block text-xs text-muted">Evaluation Prompt / Question</label>
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
            />
          </div>

          <div className={`grid gap-4 ${mode === "pairwise" ? "lg:grid-cols-2" : "grid-cols-1"}`}>
            <div>
              <label className="mb-1 block text-xs text-muted">Response A</label>
              <textarea
                rows={4}
                value={responseA}
                onChange={(e) => setResponseA(e.target.value)}
                className="w-full rounded-md border border-border bg-background p-3 text-sm"
              />
            </div>
            {mode === "pairwise" && (
              <div>
                <label className="mb-1 block text-xs text-muted">Response B</label>
                <textarea
                  rows={4}
                  value={responseB}
                  onChange={(e) => setResponseB(e.target.value)}
                  className="w-full rounded-md border border-border bg-background p-3 text-sm"
                />
              </div>
            )}
          </div>

          <button
            onClick={() => runJudge.mutate()}
            disabled={runJudge.isPending || !projectId}
            className="inline-flex items-center gap-2 rounded-md bg-accent px-4 py-2 text-xs font-medium text-white hover:bg-accent/90 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {runJudge.isPending ? "Judging..." : "Run Judge Evaluation"}
          </button>
        </div>

        {result && (
          <div className="space-y-3 rounded-lg border border-border bg-surface p-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">Judge Verdict</h2>
              <span className="rounded bg-accent/15 px-2 py-0.5 text-xs font-medium text-accent">
                Aggregate Score: {result.output.overall_score ?? "N/A"} / 5.0
              </span>
            </div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {Object.entries(result.output.artifacts.criterion_means).map(([k, v]) => (
                <div key={k} className="rounded-md border border-border bg-background p-3">
                  <div className="text-xs capitalize text-muted">{k}</div>
                  <div className="text-lg font-semibold">{v}</div>
                </div>
              ))}
            </div>
            {result.output.artifacts.judge_outputs.map((jo, i) => (
              <div key={i} className="rounded-md border border-border bg-background p-3 text-xs">
                <div className="font-semibold">
                  Judge: {jo.judge_model} {jo.winner ? `· Winner: ${jo.winner}` : ""}
                </div>
                <p className="mt-1 text-muted">{jo.explanation}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
