"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { BarChart3 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/store/auth-store";

interface LeaderboardData {
  methodology: string;
  models: {
    model_id: string;
    evaluation_count: number;
    average_score: number | null;
  }[];
}

export default function AnalyticsPage() {
  const { accessToken, workspaceId } = useAuthStore();

  const { data: leaderboard } = useQuery({
    queryKey: ["leaderboard", workspaceId],
    queryFn: () =>
      apiFetch<LeaderboardData>(
        `/workspaces/${workspaceId}/analytics/leaderboards`,
        { token: accessToken }
      ),
    enabled: !!accessToken && !!workspaceId,
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold">
            <BarChart3 className="h-5 w-5 text-accent" />
            Analytics & Model Leaderboard
          </h1>
          <p className="text-xs text-muted">
            {leaderboard?.methodology || "Ranked from actual recorded evaluation runs."}
          </p>
        </div>

        <div className="rounded-lg border border-border bg-surface p-4">
          {!leaderboard || leaderboard.models.length === 0 ? (
            <div className="py-8 text-center text-xs text-muted">
              No completed model evaluations recorded yet.
            </div>
          ) : (
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-border text-muted">
                  <th className="py-2">Rank</th>
                  <th className="py-2">Model</th>
                  <th className="py-2">Evaluations</th>
                  <th className="py-2">Mean Score</th>
                </tr>
              </thead>
              <tbody>
                {leaderboard.models.map((m, idx) => (
                  <tr key={m.model_id} className="border-b border-border/50">
                    <td className="py-2 font-semibold">#{idx + 1}</td>
                    <td className="py-2">{m.model_id}</td>
                    <td className="py-2">{m.evaluation_count}</td>
                    <td className="py-2 font-medium text-accent">
                      {m.average_score ?? "N/A"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </AppShell>
  );
}
