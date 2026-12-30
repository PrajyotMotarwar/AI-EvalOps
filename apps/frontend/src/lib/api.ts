export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL ||
  "https://ai-evalops-l58a.onrender.com/api/v1";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { token?: string | null } = {}
): Promise<T> {
  const { token, headers, ...rest } = options;
  const isFormData = typeof FormData !== "undefined" && rest.body instanceof FormData;

  const mergedHeaders: Record<string, string> = {
    ...(isFormData ? {} : { "Content-Type": "application/json" }),
    ...(headers as Record<string, string> | undefined),
  };
  if (token) {
    mergedHeaders["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...rest,
    headers: mergedHeaders,
  });

  if (res.status === 401 && path !== "/auth/auto-session" && typeof window !== "undefined") {
    try {
      const { useAuthStore } = await import("@/store/auth-store");
      const sessionRes = await fetch(`${API_BASE}/auth/auto-session`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
      });
      if (sessionRes.ok) {
        const sessionData = (await sessionRes.json()) as {
          access_token: string;
          refresh_token: string;
          default_workspace_id: string | null;
          user: { id: string; email: string; full_name: string };
        };
        useAuthStore.getState().setAuth({
          user: sessionData.user,
          accessToken: sessionData.access_token,
          refreshToken: sessionData.refresh_token,
          workspaceId: sessionData.default_workspace_id,
        });
        if (sessionData.default_workspace_id) {
          useAuthStore.getState().setWorkspaceId(sessionData.default_workspace_id);
        }
        mergedHeaders["Authorization"] = `Bearer ${sessionData.access_token}`;
        const retryRes = await fetch(`${API_BASE}${path}`, {
          ...rest,
          headers: mergedHeaders,
        });
        if (retryRes.ok) {
          const ct = retryRes.headers.get("content-type") || "";
          return (ct.includes("application/json")
            ? await retryRes.json()
            : await retryRes.text()) as T;
        }
      }
    } catch {
      // fall through to standard error handling
    }
  }

  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      msg = errBody?.error?.message || errBody?.detail || msg;
    } catch {
      // ignore non-json
    }
    throw new ApiError(msg, res.status);
  }

  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return (await res.json()) as T;
  }
  return (await res.text()) as unknown as T;
}
