"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  BookOpen,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Command,
  Cpu,
  Database,
  FileText,
  FlaskConical,
  GitBranch,
  LayoutDashboard,
  Moon,
  Scale,
  Search,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sun,
  Terminal,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/store/auth-store";

interface WorkspaceItem {
  id: string;
  name: string;
  slug: string;
}

interface ProjectItem {
  id: string;
  name: string;
  environment: string;
}

const NAV_GROUPS = [
  {
    label: "Overview",
    items: [
      { href: "/", label: "Dashboard", icon: LayoutDashboard },
      { href: "/analytics", label: "Analytics & Leaderboards", icon: BarChart3 },
    ],
  },
  {
    label: "Evaluation Studios",
    items: [
      { href: "/rag", label: "RAG Evaluation", icon: BookOpen },
      { href: "/hallucination", label: "Hallucination Detector", icon: ShieldAlert },
      { href: "/judge", label: "LLM-as-a-Judge", icon: Scale },
      { href: "/prompts", label: "Prompt Testing", icon: Terminal },
    ],
  },
  {
    label: "Operations",
    items: [
      { href: "/pipelines", label: "Pipelines & Monitor", icon: GitBranch },
      { href: "/reviews", label: "Human Review Queue", icon: CheckCircle2 },
      { href: "/gates", label: "Quality Gates", icon: ShieldCheck },
      { href: "/reports", label: "Reports & Exports", icon: FileText },
    ],
  },
  {
    label: "Data & Infrastructure",
    items: [
      { href: "/datasets", label: "Datasets & KBs", icon: Database },
      { href: "/models", label: "Models & Credentials", icon: Cpu },
      { href: "/settings", label: "Admin & Settings", icon: Settings },
    ],
  },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const {
    user,
    accessToken,
    workspaceId,
    projectId,
    theme,
    setAuth,
    setWorkspaceId,
    setProjectId,
    toggleTheme,
  } = useAuthStore();

  const [collapsed, setCollapsed] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [cmdQuery, setCmdQuery] = useState("");
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    setHydrated(true);
  }, []);

  useEffect(() => {
    if (hydrated && !accessToken) {
      apiFetch<{
        access_token: string;
        refresh_token: string;
        default_workspace_id: string | null;
        user: { id: string; email: string; full_name: string };
      }>("/auth/auto-session", { method: "POST" })
        .then((res) => {
          setAuth({
            user: res.user,
            accessToken: res.access_token,
            refreshToken: res.refresh_token,
            workspaceId: res.default_workspace_id,
          });
        })
        .catch(() => {
          // Will retry if backend is still starting
        });
    }
  }, [hydrated, accessToken, setAuth]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      } else if (e.key === "Escape") {
        setCmdOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const { data: workspaces } = useQuery({
    queryKey: ["workspaces", accessToken],
    queryFn: () =>
      apiFetch<WorkspaceItem[]>("/workspaces", { token: accessToken }),
    enabled: !!accessToken,
  });

  useEffect(() => {
    if (workspaces && workspaces.length > 0 && !workspaceId) {
      setWorkspaceId(workspaces[0].id);
    }
  }, [workspaces, workspaceId, setWorkspaceId]);

  const { data: projects } = useQuery({
    queryKey: ["projects", workspaceId, accessToken],
    queryFn: () =>
      apiFetch<ProjectItem[]>(`/workspaces/${workspaceId}/projects`, {
        token: accessToken,
      }),
    enabled: !!accessToken && !!workspaceId,
  });

  useEffect(() => {
    if (projects && projects.length > 0 && !projectId) {
      setProjectId(projects[0].id);
    }
  }, [projects, projectId, setProjectId]);

  if (!hydrated || !accessToken) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background">
        <div className="flex items-center gap-2 text-sm text-muted">
          <Activity className="h-4 w-4 animate-spin text-accent" />
          Loading AI EvalOps...
        </div>
      </div>
    );
  }

  const allItems = NAV_GROUPS.flatMap((g) => g.items);
  const filteredCmd = allItems.filter((i) =>
    i.label.toLowerCase().includes(cmdQuery.toLowerCase())
  );

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* Sidebar */}
      <aside
        className={`flex flex-col border-r border-border bg-surface transition-all duration-200 ${
          collapsed ? "w-16" : "w-64"
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-border px-3">
          {!collapsed && (
            <Link href="/" className="flex items-center gap-2 font-semibold">
              <FlaskConical className="h-5 w-5 text-accent" />
              <span className="tracking-tight">AI EvalOps</span>
            </Link>
          )}
          <button
            onClick={() => setCollapsed((c) => !c)}
            aria-label="Toggle sidebar"
            className="rounded-md p-1.5 text-muted hover:bg-background hover:text-foreground"
          >
            {collapsed ? (
              <ChevronRight className="h-4 w-4" />
            ) : (
              <ChevronLeft className="h-4 w-4" />
            )}
          </button>
        </div>

        <nav className="flex-1 space-y-4 overflow-y-auto p-2">
          {NAV_GROUPS.map((group) => (
            <div key={group.label}>
              {!collapsed && (
                <div className="px-2 pb-1 text-[11px] font-semibold uppercase tracking-wider text-muted">
                  {group.label}
                </div>
              )}
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const active = pathname === item.href;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      title={item.label}
                      className={`flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm transition-colors ${
                        active
                          ? "bg-accent/15 font-medium text-accent"
                          : "text-muted hover:bg-background hover:text-foreground"
                      }`}
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      {!collapsed && <span className="truncate">{item.label}</span>}
                    </Link>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-border p-3">
          {!collapsed && user && (
            <div className="truncate text-xs text-muted">
              <div className="font-medium text-foreground">{user.full_name}</div>
              <div className="truncate">{user.email}</div>
            </div>
          )}
        </div>
      </aside>

      {/* Main content */}
      <div className="flex flex-1 flex-col overflow-hidden">
        {/* Top bar */}
        <header className="flex h-14 items-center justify-between border-b border-border bg-surface px-4">
          <div className="flex items-center gap-3">
            <select
              aria-label="Workspace selector"
              value={workspaceId || ""}
              onChange={(e) => setWorkspaceId(e.target.value)}
              className="rounded-md border border-border bg-background px-2.5 py-1.5 text-xs font-medium"
            >
              {(workspaces || []).map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name}
                </option>
              ))}
            </select>
            <select
              aria-label="Project selector"
              value={projectId || ""}
              onChange={(e) => setProjectId(e.target.value)}
              className="rounded-md border border-border bg-background px-2.5 py-1.5 text-xs font-medium"
            >
              {(projects || []).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.environment})
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setCmdOpen(true)}
              className="flex items-center gap-2 rounded-md border border-border bg-background px-3 py-1.5 text-xs text-muted hover:text-foreground"
            >
              <Search className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Search...</span>
              <kbd className="hidden rounded bg-surface px-1.5 py-0.5 text-[10px] sm:inline-flex items-center gap-0.5">
                <Command className="h-2.5 w-2.5" />K
              </kbd>
            </button>
            <button
              onClick={toggleTheme}
              aria-label="Toggle theme"
              className="rounded-md border border-border bg-background p-1.5 text-muted hover:text-foreground"
            >
              {theme === "dark" ? (
                <Sun className="h-4 w-4" />
              ) : (
                <Moon className="h-4 w-4" />
              )}
            </button>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-6">{children}</main>
      </div>

      {/* Command Palette */}
      {cmdOpen && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 pt-24"
          onClick={() => setCmdOpen(false)}
        >
          <div
            className="w-full max-w-lg rounded-lg border border-border bg-surface p-3 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-2 border-b border-border pb-2">
              <Search className="h-4 w-4 text-muted" />
              <input
                autoFocus
                value={cmdQuery}
                onChange={(e) => setCmdQuery(e.target.value)}
                placeholder="Jump to studio or page..."
                className="w-full bg-transparent text-sm outline-none"
              />
            </div>
            <div className="mt-2 max-h-64 space-y-1 overflow-y-auto">
              {filteredCmd.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.href}
                    onClick={() => {
                      router.push(item.href);
                      setCmdOpen(false);
                      setCmdQuery("");
                    }}
                    className="flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-sm hover:bg-background"
                  >
                    <Icon className="h-4 w-4 text-accent" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
