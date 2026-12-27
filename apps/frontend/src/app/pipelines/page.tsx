"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GitBranch, Play, Plus } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/store/auth-store";

interface PipelineItem {
  id: string;
  name: string;
  version: number;
  is_active: boolean;
}

export default function PipelinesPage() {
  const { accessToken, workspaceId, projectId } = useAuthStore();
  const qc = useQueryClient();
  const [name, setName] = useState("Full EvalOps Pipeline");
  const [lastRun, setLastRun] = useState<{ run_id: string; status: string } | null>(null);

  const { data: pipelines } = useQuery({
    queryKey: ["pipelines", workspaceId],
    queryFn: () =>
      apiFetch<PipelineItem[]>(`/workspaces/${workspaceId}/pipelines`, {
        token: accessToken,
      }),
    enabled: !!accessToken && !!workspaceId,
  });

  const createPipeline = useMutation({
    mutationFn: () =>
      apiFetch(`/workspaces/${workspaceId}/pipelines`, {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          project_id: projectId,
          name,
          steps: [
            { step_order: 1, name: "rag_eval", module: "rag" },
            { step_order: 2, name: "hallucination_check", module: "hallucination" },
            { step_order: 3, name: "judge_eval", module: "judge" },
          ],
        }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["pipelines", workspaceId] }),
  });

  const runPipeline = useMutation({
    mutationFn: (id: string) =>
      apiFetch<{ run_id: string; status: string }>(
        `/workspaces/${workspaceId}/pipelines/${id}/run`,
        { method: "POST", token: accessToken }
      ),
    onSuccess: (data) => setLastRun(data),
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold">
            <GitBranch className="h-5 w-5 text-accent" />
            Evaluation Pipelines
          </h1>
          <p className="text-xs text-muted">
            Orchestrate multi-step RAG, Hallucination, Judge, and Prompt evaluations.
          </p>
        </div>

        <div className="flex gap-2 rounded-lg border border-border bg-surface p-4">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="flex-1 rounded-md border border-border bg-background px-3 py-2 text-sm"
          />
          <button
            onClick={() => createPipeline.mutate()}
            disabled={!projectId || createPipeline.isPending}
            className="inline-flex items-center gap-1.5 rounded-md bg-accent px-4 py-2 text-xs font-medium text-white"
          >
            <Plus className="h-3.5 w-3.5" />
            Create 3-Step Pipeline
          </button>
        </div>

        {lastRun && (
          <div className="rounded-md border border-emerald-500/40 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-400">
            Pipeline run {lastRun.run_id.slice(0, 8)} finished with status: {lastRun.status}
          </div>
        )}

        <div className="space-y-2">
          {(pipelines || []).map((p) => (
            <div
              key={p.id}
              className="flex items-center justify-between rounded-lg border border-border bg-surface p-4"
            >
              <div>
                <div className="text-sm font-semibold">{p.name}</div>
                <div className="text-xs text-muted">Version {p.version}</div>
              </div>
              <button
                onClick={() => runPipeline.mutate(p.id)}
                className="inline-flex items-center gap-1.5 rounded-md bg-accent px-3 py-1.5 text-xs font-medium text-white"
              >
                <Play className="h-3.5 w-3.5" />
                Run Now
              </button>
            </div>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
