"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/store/auth-store";

interface GateItem {
  id: string;
  name: string;
  conditions: { metric_name: string; operator: string; threshold: number }[];
}

export default function QualityGatesPage() {
  const { accessToken, workspaceId, projectId } = useAuthStore();
  const qc = useQueryClient();
  const [name, setName] = useState("Production Faithfulness Gate");
  const [metric, setMetric] = useState("faithfulness");
  const [threshold, setThreshold] = useState("0.75");

  const { data: gates } = useQuery({
    queryKey: ["gates", workspaceId],
    queryFn: () =>
      apiFetch<GateItem[]>(`/workspaces/${workspaceId}/quality-gates`, {
        token: accessToken,
      }),
    enabled: !!accessToken && !!workspaceId,
  });

  const createGate = useMutation({
    mutationFn: () =>
      apiFetch(`/workspaces/${workspaceId}/quality-gates`, {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          project_id: projectId,
          name,
          conditions: [
            {
              metric_name: metric,
              operator: ">=",
              threshold: Number(threshold),
              required: true,
            },
          ],
        }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["gates", workspaceId] }),
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold">
            <ShieldCheck className="h-5 w-5 text-accent" />
            Quality Gates
          </h1>
          <p className="text-xs text-muted">
            Enforce release thresholds. Missing required metrics return insufficient_data and never silently pass.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-3 rounded-lg border border-border bg-surface p-4 sm:grid-cols-4">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Gate name"
            className="rounded-md border border-border bg-background px-3 py-2 text-xs sm:col-span-2"
          />
          <input
            value={metric}
            onChange={(e) => setMetric(e.target.value)}
            placeholder="Metric name"
            className="rounded-md border border-border bg-background px-3 py-2 text-xs"
          />
          <div className="flex gap-2">
            <input
              type="number"
              step="0.05"
              value={threshold}
              onChange={(e) => setThreshold(e.target.value)}
              className="w-24 rounded-md border border-border bg-background px-3 py-2 text-xs"
            />
            <button
              onClick={() => createGate.mutate()}
              disabled={!projectId}
              className="inline-flex flex-1 items-center justify-center gap-1 rounded-md bg-accent px-3 py-2 text-xs font-medium text-white"
            >
              <Plus className="h-3.5 w-3.5" />
              Add
            </button>
          </div>
        </div>

        <div className="space-y-2">
          {(gates || []).map((g) => (
            <div key={g.id} className="rounded-lg border border-border bg-surface p-4 text-xs">
              <div className="text-sm font-semibold">{g.name}</div>
              <div className="mt-1 text-muted">
                {g.conditions.map((c, i) => (
                  <span key={i} className="mr-3">
                    {c.metric_name} {c.operator} {c.threshold}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
