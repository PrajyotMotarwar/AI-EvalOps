"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Cpu, Plus, RefreshCw } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/store/auth-store";

interface ModelItem {
  id: string;
  provider: string;
  model_identifier: string;
  display_name: string;
  is_local: boolean;
}

export default function ModelsPage() {
  const { accessToken, workspaceId } = useAuthStore();
  const qc = useQueryClient();
  const [provider, setProvider] = useState("ollama");
  const [modelId, setModelId] = useState("llama3.1:8b");
  const [displayName, setDisplayName] = useState("Llama 3.1 8B (Local)");
  const [discovered, setDiscovered] = useState<string[]>([]);
  const [credName, setCredName] = useState("");
  const [credKey, setCredKey] = useState("");

  const { data: models } = useQuery({
    queryKey: ["models", workspaceId],
    queryFn: () =>
      apiFetch<ModelItem[]>(`/workspaces/${workspaceId}/models`, {
        token: accessToken,
      }),
    enabled: !!accessToken && !!workspaceId,
  });

  const registerModel = useMutation({
    mutationFn: () =>
      apiFetch(`/workspaces/${workspaceId}/models`, {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          provider,
          model_identifier: modelId,
          display_name: displayName,
          is_local: provider === "ollama",
        }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["models", workspaceId] }),
  });

  const discoverOllama = async () => {
    try {
      const res = await apiFetch<{ models: { name: string }[] }>(
        `/workspaces/${workspaceId}/models/discover/ollama`,
        { token: accessToken }
      );
      setDiscovered(res.models.map((m) => m.name));
    } catch {
      setDiscovered([]);
    }
  };

  const saveCredential = useMutation({
    mutationFn: () =>
      apiFetch(`/workspaces/${workspaceId}/credentials`, {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({ provider, name: credName, api_key: credKey }),
      }),
    onSuccess: () => {
      setCredName("");
      setCredKey("");
    },
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold">
            <Cpu className="h-5 w-5 text-accent" />
            Model Registry & Encrypted Credentials
          </h1>
          <p className="text-xs text-muted">
            Register local Ollama models or external AI providers. API keys are encrypted with Fernet and never returned.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="space-y-3 rounded-lg border border-border bg-surface p-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">Register Model</h2>
              <button
                onClick={discoverOllama}
                className="inline-flex items-center gap-1 rounded border border-border px-2 py-1 text-xs hover:text-accent"
              >
                <RefreshCw className="h-3 w-3" />
                Discover Ollama
              </button>
            </div>
            {discovered.length > 0 && (
              <div className="flex flex-wrap gap-1.5 text-[11px]">
                {discovered.map((m) => (
                  <button
                    key={m}
                    onClick={() => {
                      setProvider("ollama");
                      setModelId(m);
                      setDisplayName(`Ollama ${m}`);
                    }}
                    className="rounded bg-accent/15 px-2 py-0.5 text-accent"
                  >
                    {m}
                  </button>
                ))}
              </div>
            )}
            <select
              value={provider}
              onChange={(e) => setProvider(e.target.value)}
              className="w-full rounded-md border border-border bg-background px-3 py-2 text-xs"
            >
              <option value="ollama">Ollama (Local)</option>
              <option value="openai">OpenAI</option>
              <option value="anthropic">Anthropic</option>
              <option value="gemini">Google Gemini</option>
              <option value="groq">Groq</option>
              <option value="openrouter">OpenRouter</option>
              <option value="deepseek">DeepSeek</option>
              <option value="mistral">Mistral AI</option>
            </select>
            <input
              value={modelId}
              onChange={(e) => setModelId(e.target.value)}
              placeholder="Model identifier (e.g. llama3.1:8b)"
              className="w-full rounded-md border border-border bg-background px-3 py-2 text-xs"
            />
            <input
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Display name"
              className="w-full rounded-md border border-border bg-background px-3 py-2 text-xs"
            />
            <button
              onClick={() => registerModel.mutate()}
              className="inline-flex items-center gap-1.5 rounded-md bg-accent px-4 py-2 text-xs font-medium text-white"
            >
              <Plus className="h-3.5 w-3.5" />
              Register Model
            </button>
          </div>

          <div className="space-y-3 rounded-lg border border-border bg-surface p-4">
            <h2 className="text-sm font-semibold">Add Encrypted Provider Credential</h2>
            <input
              value={credName}
              onChange={(e) => setCredName(e.target.value)}
              placeholder="Credential name (e.g. prod-openai)"
              className="w-full rounded-md border border-border bg-background px-3 py-2 text-xs"
            />
            <input
              type="password"
              value={credKey}
              onChange={(e) => setCredKey(e.target.value)}
              placeholder="API Key (stored encrypted at rest)"
              className="w-full rounded-md border border-border bg-background px-3 py-2 text-xs"
            />
            <button
              onClick={() => saveCredential.mutate()}
              disabled={!credName || !credKey}
              className="rounded-md border border-border bg-background px-4 py-2 text-xs font-medium hover:text-accent disabled:opacity-50"
            >
              Save Encrypted Key
            </button>
          </div>
        </div>

        <div className="space-y-2">
          {(models || []).map((m) => (
            <div
              key={m.id}
              className="flex items-center justify-between rounded-lg border border-border bg-surface p-3 text-xs"
            >
              <div>
                <span className="font-semibold">{m.display_name}</span>
                <span className="ml-2 text-muted">
                  ({m.provider}:{m.model_identifier})
                </span>
              </div>
              <span className="rounded bg-background px-2 py-0.5 text-[10px] uppercase text-muted">
                {m.is_local ? "Local" : "Cloud"}
              </span>
            </div>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
