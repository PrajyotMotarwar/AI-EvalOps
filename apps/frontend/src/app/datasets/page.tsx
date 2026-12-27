"use client";

import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Database, Upload } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/store/auth-store";

interface DatasetItem {
  id: string;
  name: string;
  source_type: string;
  created_at: string;
}

export default function DatasetsPage() {
  const { accessToken, workspaceId, projectId } = useAuthStore();
  const qc = useQueryClient();
  const [name, setName] = useState("Evaluation Dataset");
  const [msg, setMsg] = useState<string | null>(null);

  const { data: datasets } = useQuery({
    queryKey: ["datasets", workspaceId],
    queryFn: () =>
      apiFetch<DatasetItem[]>(`/workspaces/${workspaceId}/datasets`, {
        token: accessToken,
      }),
    enabled: !!accessToken && !!workspaceId,
  });

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !projectId) return;
    const fd = new FormData();
    fd.append("project_id", projectId);
    fd.append("name", name || file.name);
    fd.append("file", file);
    const res = await apiFetch<{ version: { sample_count: number; version_number: number } }>(
      `/workspaces/${workspaceId}/datasets/upload`,
      { method: "POST", token: accessToken, body: fd }
    );
    setMsg(`Uploaded v${res.version.version_number} with ${res.version.sample_count} samples.`);
    qc.invalidateQueries({ queryKey: ["datasets", workspaceId] });
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold">
            <Database className="h-5 w-5 text-accent" />
            Datasets & Versions
          </h1>
          <p className="text-xs text-muted">
            Upload CSV, JSON, or JSONL evaluation datasets with immutable SHA-256 versioning.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-surface p-4">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Dataset name"
            className="rounded-md border border-border bg-background px-3 py-2 text-xs"
          />
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-md bg-accent px-4 py-2 text-xs font-medium text-white">
            <Upload className="h-3.5 w-3.5" />
            <span>Upload CSV / JSON / JSONL</span>
            <input type="file" accept=".csv,.json,.jsonl" className="hidden" onChange={handleUpload} />
          </label>
        </div>

        {msg && (
          <div className="rounded-md border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-400">
            {msg}
          </div>
        )}

        <div className="space-y-2">
          {(datasets || []).map((d) => (
            <div
              key={d.id}
              className="flex items-center justify-between rounded-lg border border-border bg-surface p-4 text-xs"
            >
              <div>
                <div className="text-sm font-semibold">{d.name}</div>
                <div className="text-muted">Source: {d.source_type}</div>
              </div>
              <div className="text-muted">{new Date(d.created_at).toLocaleDateString()}</div>
            </div>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
