"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Key, Settings } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/store/auth-store";

interface ApiKeyItem {
  id: string;
  name: string;
  key_prefix: string;
  revoked_at: string | null;
}

export default function SettingsPage() {
  const { accessToken, workspaceId } = useAuthStore();
  const qc = useQueryClient();
  const [keyName, setKeyName] = useState("SDK Integration Key");
  const [newRawKey, setNewRawKey] = useState<string | null>(null);

  const { data: keys } = useQuery({
    queryKey: ["api-keys", workspaceId],
    queryFn: () =>
      apiFetch<ApiKeyItem[]>(`/workspaces/${workspaceId}/api-keys`, {
        token: accessToken,
      }),
    enabled: !!accessToken && !!workspaceId,
  });

  const createKey = useMutation({
    mutationFn: () =>
      apiFetch<{ raw_key: string }>(`/workspaces/${workspaceId}/api-keys`, {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({ name: keyName }),
      }),
    onSuccess: (data) => {
      setNewRawKey(data.raw_key);
      qc.invalidateQueries({ queryKey: ["api-keys", workspaceId] });
    },
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold">
            <Settings className="h-5 w-5 text-accent" />
            Administration & API Keys
          </h1>
          <p className="text-xs text-muted">
            Manage scoped workspace API keys for the Python SDK and CI/CD pipelines.
          </p>
        </div>

        <div className="space-y-3 rounded-lg border border-border bg-surface p-4">
          <h2 className="flex items-center gap-2 text-sm font-semibold">
            <Key className="h-4 w-4 text-accent" />
            Create Scoped API Key
          </h2>
          <div className="flex gap-2">
            <input
              value={keyName}
              onChange={(e) => setKeyName(e.target.value)}
              className="flex-1 rounded-md border border-border bg-background px-3 py-2 text-xs"
            />
            <button
              onClick={() => createKey.mutate()}
              className="rounded-md bg-accent px-4 py-2 text-xs font-medium text-white"
            >
              Generate Key
            </button>
          </div>
          {newRawKey && (
            <div className="rounded-md border border-amber-500/40 bg-amber-500/10 p-3 text-xs">
              <div className="font-semibold text-amber-400">
                Copy this key now — it will not be shown again:
              </div>
              <code className="mt-1 block break-all text-foreground">{newRawKey}</code>
            </div>
          )}
        </div>

        <div className="space-y-2">
          {(keys || []).map((k) => (
            <div
              key={k.id}
              className="flex items-center justify-between rounded-lg border border-border bg-surface p-3 text-xs"
            >
              <div>
                <span className="font-semibold">{k.name}</span>
                <span className="ml-2 text-muted">({k.key_prefix}...)</span>
              </div>
              <span className={k.revoked_at ? "text-red-400" : "text-emerald-400"}>
                {k.revoked_at ? "Revoked" : "Active"}
              </span>
            </div>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
