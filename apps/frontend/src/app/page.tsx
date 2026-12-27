"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/store/auth-store";

interface OverviewData {
  total_projects: number;
  total_evaluations: number;
  successful_evaluations: number;
  failed_evaluations: number;
  average_quality_score: number | null;
  rag_faithfulness_score: number | null;
  hallucination_rate: number | null;
  judge_evaluation_score: number | null;
  prompt_regression_rate: number | null;
  total_api_cost_usd: number;
  average_latency_ms: number | null;
}

interface EvalRunItem {
  id: string;
  module: string;
  status: string;
  model_id: string | null;
  overall_score: number | null;
  created_at: string;
}

function fmtMetric(val: number | null | undefined, suffix = ""): string {
  if (val === null || val === undefined) return "N/A";
  return `${val}${suffix}`;
}

export default function OverviewPage() {
  const { accessToken, workspaceId } = useAuthStore();

  const { data: overview, isLoading } = useQuery({
    queryKey: ["overview", workspaceId],
    queryFn: () =>
      apiFetch<OverviewData>(
        `/workspaces/${workspaceId}/analytics/overview`,
        { token: accessToken }
      ),
    enabled: !!accessToken && !!workspaceId,
  });

  const { data: recentRuns } = useQuery({
    queryKey: ["recent-runs", workspaceId],
    queryFn: () =>
      apiFetch<EvalRunItem[]>(
        `/workspaces/${workspaceId}/evaluations?limit=10`,
        { token: accessToken }
      ),
    enabled: !!accessToken && !!workspaceId,
  });

  const chartData = [
    { name: "RAG Faithfulness", score: overview?.rag_faithfulness_score ?? 0 },
    { name: "Avg Quality", score: overview?.average_quality_score ?? 0 },
    {
      name: "Judge (norm)",
      score: overview?.judge_evaluation_score
        ? Number((overview.judge_evaluation_score / 5).toFixed(3))
        : 0,
    },
  ];

  const cards = [
    { label: "Total Projects", value: overview?.total_projects ?? 0 },
    { label: "Total Evaluations", value: overview?.total_evaluations ?? 0 },
    { label: "Successful Runs", value: overview?.successful_evaluations ?? 0 },
    { label: "Failed Runs", value: overview?.failed_evaluations ?? 0 },
    { label: "Avg Quality Score", value: fmtMetric(overview?.average_quality_score) },
    { label: "RAG Faithfulness", value: fmtMetric(overview?.rag_faithfulness_score) },
    { label: "Hallucination Rate", value: fmtMetric(overview?.hallucination_rate) },
    { label: "Judge Score", value: fmtMetric(overview?.judge_evaluation_score) },
    { label: "Prompt Regression Rate", value: fmtMetric(overview?.prompt_regression_rate) },
    { label: "Total API Cost", value: `$${(overview?.total_api_cost_usd ?? 0).toFixed(4)}` },
    { label: "Avg Latency", value: fmtMetric(overview?.average_latency_ms, " ms") },
  ];

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">
            Evaluation Overview
          </h1>
          <p className="text-xs text-muted">
            Live workspace metrics recorded in PostgreSQL across all four evaluation studios.
          </p>
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {cards.map((c) => (
            <div
              key={c.label}
              className="rounded-lg border border-border bg-surface p-4"
            >
              <div className="text-xs text-muted">{c.label}</div>
              <div className="mt-1 text-xl font-semibold">
                {isLoading ? "..." : c.value}
              </div>
            </div>
          ))}
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="rounded-lg border border-border bg-surface p-4">
            <h2 className="mb-3 text-sm font-semibold">Quality Breakdown</h2>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                  <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                  <YAxis domain={[0, 1]} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="score" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-lg border border-border bg-surface p-4">
            <h2 className="mb-3 text-sm font-semibold">Recent Evaluations</h2>
            {!recentRuns || recentRuns.length === 0 ? (
              <div className="py-12 text-center text-xs text-muted">
                No evaluations executed yet. Launch a studio on the left to run your first evaluation.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-border text-muted">
                      <th className="py-2">Module</th>
                      <th className="py-2">Model</th>
                      <th className="py-2">Status</th>
                      <th className="py-2">Score</th>
                    </tr>
                  </thead>
                  <tbody>
                    {recentRuns.map((r) => (
                      <tr key={r.id} className="border-b border-border/50">
                        <td className="py-2 font-medium uppercase">{r.module}</td>
                        <td className="py-2 text-muted">{r.model_id || "—"}</td>
                        <td className="py-2">{r.status}</td>
                        <td className="py-2">{fmtMetric(r.overall_score)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
