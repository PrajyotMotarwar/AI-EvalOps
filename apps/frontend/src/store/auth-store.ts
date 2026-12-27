"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
}

interface AuthState {
  user: AuthUser | null;
  accessToken: string | null;
  refreshToken: string | null;
  workspaceId: string | null;
  projectId: string | null;
  theme: "dark" | "light";
  setAuth: (data: {
    user: AuthUser;
    accessToken: string;
    refreshToken: string;
    workspaceId?: string | null;
  }) => void;
  setWorkspaceId: (id: string) => void;
  setProjectId: (id: string | null) => void;
  toggleTheme: () => void;
  logout: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      user: null,
      accessToken: null,
      refreshToken: null,
      workspaceId: null,
      projectId: null,
      theme: "dark",
      setAuth: ({ user, accessToken, refreshToken, workspaceId }) =>
        set((state) => ({
          user,
          accessToken,
          refreshToken,
          workspaceId: workspaceId ?? state.workspaceId,
        })),
      setWorkspaceId: (workspaceId) => set({ workspaceId, projectId: null }),
      setProjectId: (projectId) => set({ projectId }),
      toggleTheme: () =>
        set((state) => ({ theme: state.theme === "dark" ? "light" : "dark" })),
      logout: () =>
        set({
          user: null,
          accessToken: null,
          refreshToken: null,
          workspaceId: null,
          projectId: null,
        }),
    }),
    {
      name: "evalops-auth-storage",
    }
  )
);
