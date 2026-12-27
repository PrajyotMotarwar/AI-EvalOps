"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileText } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { API_BASE, apiFetch } from "@/lib/api";
import { useAuthStore } from "@/store/auth-store";

interface ReportItem {
  id: string;
  title: string;
  format: string;
  evaluation_run_id: string;
  created_at: string;
}

interface EvalRunItem {
  id: string;
  module: string;
  overall_score: number | null;
}

export default function ReportsPage() {
  const { accessToken, workspaceId } = useAuthStore();
  const qc = useQueryClient();
  const [runId, setRunId] = useState("");
  const [format, setFormat] = useState("pdf");
  const [title, setTitle] = useState("AI EvalOps Evaluation Report");

  const { data: runs } = useQuery({
    queryKey: ["eval-runs-reports", workspaceId],
    queryFn: () =>
      apiFetch<EvalRunItem[]>(`/workspaces/${workspaceId}/evaluations?limit=20`, {
        token: accessToken,
      }),
    enabled: !!accessToken && !!workspaceId,
  });

  const { data: reports } = useQuery({
    queryKey: ["reports", workspaceId],
    queryFn: () =>
      apiFetch<ReportItem[]>(`/workspaces/${workspaceId}/reports`, {
        token: accessToken,
      }),
    enabled: !!accessToken && !!workspaceId,
  });

  const genReport = useMutation({
    mutationFn: () =>
      apiFetch(`/workspaces/${workspaceId}/reports/generate`, {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({ evaluation_run_id: runId, title, format }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["reports", workspaceId] }),
  });

  const downloadReport = async (rep: ReportItem) => {
    const res = await fetch(
      `${API_BASE}/workspaces/${workspaceId}/reports/${rep.id}/download`,
      { headers: { Authorization: `Bearer ${accessToken}` } }
    );
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${rep.title}.${rep.format}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold">
            <FileText className="h-5 w-5 text-accent" />
            Reports & Exports
          </h1>
          <p className="text-xs text-muted">
            Generate PDF, Excel (XLSX), CSV, and JSON evaluation reports from persisted runs.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-3 rounded-lg border border-border bg-surface p-4 sm:grid-cols-4">
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="rounded-md border border-border bg-background px-3 py-2 text-xs"
          />
          <select
            value={runId}
            onChange={(e) => setRunId(e.target.value)}
            className="rounded-md border border-border bg-background px-3 py-2 text-xs"
          >
            <option value="">Select evaluation run...</option>
            {(runs || []).map((r) => (
              <option key={r.id} value={r.id}>
                {r.module.toUpperCase()} · {r.id.slice(0, 8)} (Score: {r.overall_score ?? "N/A"})
              </option>
            ))}
          </select>
          <select
            value={format}
            onChange={(e) => setFormat(e.target.value)}
            className="rounded-md border border-border bg-background px-3 py-2 text-xs"
          >
            <option value="pdf">PDF Report</option>
            <option value="xlsx">Excel (XLSX)</option>
            <option value="csv">CSV</option>
            <option value="json">JSON</option>
          </select>
          <button
            onClick={() => genReport.mutate()}
            disabled={!runId || genReport.isPending}
            className="rounded-md bg-accent px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
          >
            Generate Report
          </button>
        </div>

        <div className="space-y-2">
          {(reports || []).map((rep) => (
            <div
              key={rep.id}
              className="flex items-center justify-between rounded-lg border border-border bg-surface p-4 text-xs"
            >
              <div>
                <div className="font-semibold">{rep.title}</div>
                <div className="text-muted uppercase">{rep.format}</div>
              </div>
              <button
                onClick={() => downloadReport(rep)}
                className="inline-flex items-center gap-1.5 rounded-md border border-border bg-background px-3 py-1.5 hover:text-accent"
              >
                <Download className="h-3.5 w-3.5" />
                Download
              </button>
            </div>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
