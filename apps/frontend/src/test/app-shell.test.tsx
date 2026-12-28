import React from "react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppShell } from "@/components/AppShell";
import { useAuthStore } from "@/store/auth-store";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ push: vi.fn() }),
}));

describe("AppShell", () => {
  it("renders dashboard navigation directly without login redirect", () => {
    useAuthStore.setState({
      user: { id: "u1", email: "operator@evalops.local", full_name: "EvalOps Operator" },
      accessToken: "test-token",
      refreshToken: "test-refresh",
      workspaceId: "ws1",
      projectId: "proj1",
    });

    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <AppShell>
          <div>Dashboard Content</div>
        </AppShell>
      </QueryClientProvider>
    );
    expect(screen.getByText("AI EvalOps")).toBeInTheDocument();
    expect(screen.getByText("Dashboard Content")).toBeInTheDocument();
  });
});
