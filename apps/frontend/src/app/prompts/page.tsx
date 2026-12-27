"use client";

import React, { useState } from "react";
import dynamic from "next/dynamic";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Play, Plus, Terminal } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/store/auth-store";

const MonacoEditor = dynamic(() => import("@monaco-editor/react"), { ssr: false });

interface PromptItem {
  id: string;
  name: string;
  active_version_id: string | null;
}

export default function PromptTestingPage() {
  const { accessToken, workspaceId, projectId, theme } = useAuthStore();
  const qc = useQueryClient();

  const [name, setName] = useState("Customer Support QA");
  const [templateText, setTemplateText] = useState(
    "Answer the user question concisely about {{ topic }}."
  );
  const [selectedPromptId, setSelectedPromptId] = useState("");
  const [provider, setProvider] = useState<"ollama" | "deterministic_test">("ollama");
  const [modelId, setModelId] = useState("llama3.1:8b");
  const [testTopic, setTestTopic] = useState("AI EvalOps");
  const [requiredKeyword, setRequiredKeyword] = useState("AI EvalOps");
  const [runResult, setRunResult] = useState<{
    run_id: string;
    output: {
      overall_score: number | null;
      artifacts: {
        regression: { regression_detected: boolean; reasons: string[] };
        case_results: { name: string; output: string; passed: boolean }[];
      };
    };
  } | null>(null);

  const { data: prompts } = useQuery({
    queryKey: ["prompts", workspaceId],
    queryFn: () =>
      apiFetch<PromptItem[]>(`/workspaces/${workspaceId}/prompts`, {
        token: accessToken,
      }),
    enabled: !!accessToken && !!workspaceId,
  });

  const createPrompt = useMutation({
    mutationFn: async () => {
      const created = await apiFetch<{ id: string }>(
        `/workspaces/${workspaceId}/prompts`,
        {
          method: "POST",
          token: accessToken,
          body: JSON.stringify({
            project_id: projectId,
            name,
            template_text: templateText,
          }),
        }
      );
      await apiFetch(`/workspaces/${workspaceId}/prompts/${created.id}/test-cases`, {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          name: "default_keyword_check",
          input_variables: { topic: testTopic },
          assertions: [{ type: "contains_all", value: [requiredKeyword] }],
        }),
      });
      return created;
    },
    onSuccess: (created) => {
      setSelectedPromptId(created.id);
      qc.invalidateQueries({ queryKey: ["prompts", workspaceId] });
    },
  });

  const runTests = useMutation({
    mutationFn: () =>
      apiFetch<NonNullable<typeof runResult>>(
        `/workspaces/${workspaceId}/prompts/${selectedPromptId}/run`,
        {
          method: "POST",
          token: accessToken,
          body: JSON.stringify({
            provider,
            model_identifier: provider === "ollama" ? modelId : "det-v1",
          }),
        }
      ),
    onSuccess: (data) => setRunResult(data),
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold">
            <Terminal className="h-5 w-5 text-accent" />
            Prompt Testing Studio
          </h1>
          <p className="text-xs text-muted">
            Author Jinja2 templates in Monaco Editor, manage immutable versions, and detect regressions.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="space-y-3 rounded-lg border border-border bg-surface p-4">
            <h2 className="text-sm font-semibold">Create & Select Prompt</h2>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Prompt name"
              className="w-full rounded-md border border-border bg-background px-3 py-2 text-xs"
            />
            <input
              value={testTopic}
              onChange={(e) => setTestTopic(e.target.value)}
              placeholder="Test variable: topic"
              className="w-full rounded-md border border-border bg-background px-3 py-2 text-xs"
            />
            <input
              value={requiredKeyword}
              onChange={(e) => setRequiredKeyword(e.target.value)}
              placeholder="Required keyword assertion"
              className="w-full rounded-md border border-border bg-background px-3 py-2 text-xs"
            />
            <button
              onClick={() => createPrompt.mutate()}
              disabled={createPrompt.isPending || !projectId}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-md bg-accent py-2 text-xs font-medium text-white disabled:opacity-50"
            >
              <Plus className="h-3.5 w-3.5" />
              Save Prompt & Test Case
            </button>

            <div className="pt-2">
              <label className="mb-1 block text-xs text-muted">Saved Prompts</label>
              <select
                value={selectedPromptId}
                onChange={(e) => setSelectedPromptId(e.target.value)}
                className="w-full rounded-md border border-border bg-background px-2.5 py-2 text-xs"
              >
                <option value="">Select a prompt...</option>
                {(prompts || []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>

            {selectedPromptId && (
              <div className="space-y-2 pt-2">
                <select
                  value={provider}
                  onChange={(e) => setProvider(e.target.value as "ollama" | "deterministic_test")}
                  className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-xs"
                >
                  <option value="ollama">Ollama (Local)</option>
                  <option value="deterministic_test">Deterministic Test</option>
                </select>
                {provider === "ollama" && (
                  <input
                    value={modelId}
                    onChange={(e) => setModelId(e.target.value)}
                    placeholder="llama3.1:8b"
                    className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-xs"
                  />
                )}
                <button
                  onClick={() => runTests.mutate()}
                  disabled={runTests.isPending}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-md border border-accent bg-accent/15 py-2 text-xs font-medium text-accent"
                >
                  <Play className="h-3.5 w-3.5" />
                  {runTests.isPending ? "Running Suite..." : "Run Prompt Tests"}
                </button>
              </div>
            )}
          </div>

          <div className="overflow-hidden rounded-lg border border-border bg-surface lg:col-span-2">
            <div className="border-b border-border px-4 py-2 text-xs font-semibold">
              Sandboxed Jinja2 Prompt Editor
            </div>
            <div className="h-72">
              <MonacoEditor
                height="100%"
                defaultLanguage="markdown"
                theme={theme === "dark" ? "vs-dark" : "light"}
                value={templateText}
                onChange={(v) => setTemplateText(v || "")}
                options={{ minimap: { enabled: false }, fontSize: 13 }}
              />
            </div>
          </div>
        </div>

        {runResult && (
          <div className="space-y-3 rounded-lg border border-border bg-surface p-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">Test Suite Results</h2>
              <span className="rounded bg-accent/15 px-2 py-0.5 text-xs font-medium text-accent">
                Pass Rate: {((runResult.output.overall_score ?? 0) * 100).toFixed(0)}%
              </span>
            </div>
            {runResult.output.artifacts.case_results.map((c, idx) => (
              <div
                key={idx}
                className="rounded-md border border-border bg-background p-3 text-xs"
              >
                <div className="flex items-center justify-between font-semibold">
                  <span>{c.name}</span>
                  <span className={c.passed ? "text-emerald-400" : "text-red-400"}>
                    {c.passed ? "PASS" : "FAIL"}
                  </span>
                </div>
                <p className="mt-1 text-muted">{c.output}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
