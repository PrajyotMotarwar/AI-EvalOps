"use client";

import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/store/auth-store";

interface ReviewItem {
  id: string;
  evaluation_run_id: string;
  target_type: string;
  target_id: string;
  status: string;
  original_verdict: string | null;
  corrected_verdict: string | null;
  comments: string | null;
}

export default function ReviewsPage() {
  const { accessToken, workspaceId } = useAuthStore();
  const qc = useQueryClient();

  const { data: reviews } = useQuery({
    queryKey: ["reviews", workspaceId],
    queryFn: () =>
      apiFetch<ReviewItem[]>(`/workspaces/${workspaceId}/reviews`, {
        token: accessToken,
      }),
    enabled: !!accessToken && !!workspaceId,
  });

  const decide = useMutation({
    mutationFn: ({ id, status }: { id: string; status: "approved" | "rejected" }) =>
      apiFetch(`/workspaces/${workspaceId}/reviews/${id}`, {
        method: "PATCH",
        token: accessToken,
        body: JSON.stringify({ status }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["reviews", workspaceId] }),
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold">
            <CheckCircle2 className="h-5 w-5 text-accent" />
            Human Review Queue
          </h1>
          <p className="text-xs text-muted">
            Audit, approve, or override automated claim and judge verdicts while preserving original scores.
          </p>
        </div>

        {!reviews || reviews.length === 0 ? (
          <div className="rounded-lg border border-border bg-surface p-8 text-center text-xs text-muted">
            No items in the review queue. Flag any claim in the Hallucination Detector to review it here.
          </div>
        ) : (
          <div className="space-y-3">
            {reviews.map((r) => (
              <div
                key={r.id}
                className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-border bg-surface p-4 text-xs"
              >
                <div>
                  <div className="font-semibold uppercase">
                    {r.target_type} #{r.target_id} · Status: {r.status}
                  </div>
                  <div className="text-muted">
                    Original Verdict: {r.original_verdict || "—"} | Run: {r.evaluation_run_id.slice(0, 8)}
                  </div>
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={() => decide.mutate({ id: r.id, status: "approved" })}
                    className="rounded bg-emerald-600 px-3 py-1.5 font-medium text-white"
                  >
                    Approve
                  </button>
                  <button
                    onClick={() => decide.mutate({ id: r.id, status: "rejected" })}
                    className="rounded bg-red-600 px-3 py-1.5 font-medium text-white"
                  >
                    Reject
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
