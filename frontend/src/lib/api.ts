import type {
  AuthStatusResponse,
  GitHubPullListResponse,
  GitHubRepoListResponse,
  HealthResponse,
  PublishReviewRequest,
  PublishReviewResponse,
  SampleListResponse,
} from "@/lib/types";

const DEFAULT_API_BASE_URL = "http://localhost:8000";

export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  const base = configured && configured.length > 0 ? configured : DEFAULT_API_BASE_URL;
  return base.replace(/\/+$/, "");
}

async function fetchJsonWithTimeout<T>(
  path: string,
  options: { timeoutMs?: number; signal?: AbortSignal; credentials?: RequestCredentials } = {},
): Promise<T> {
  const timeoutMs = options.timeoutMs ?? 15_000;
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  const forwardAbort = () => controller.abort();
  if (options.signal) {
    if (options.signal.aborted) {
      clearTimeout(timeoutId);
      throw new DOMException("Aborted", "AbortError");
    }
    options.signal.addEventListener("abort", forwardAbort, { once: true });
  }

  try {
    const response = await fetch(`${getApiBaseUrl()}${path}`, {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
      credentials: options.credentials,
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new Error(`Request failed with status ${response.status}`);
    }
    return (await response.json()) as T;
  } finally {
    clearTimeout(timeoutId);
    options.signal?.removeEventListener("abort", forwardAbort);
  }
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return fetchJsonWithTimeout<HealthResponse>("/api/health", { timeoutMs: 25_000, signal });
}

export function fetchSamples(signal?: AbortSignal): Promise<SampleListResponse> {
  return fetchJsonWithTimeout<SampleListResponse>("/api/samples", {
    timeoutMs: 15_000,
    signal,
  });
}

export function getGitHubLoginUrl(redirectPath = "/"): string {
  const safePath = redirectPath.startsWith("/") ? redirectPath : "/";
  return `${getApiBaseUrl()}/api/auth/github/login?redirect=${encodeURIComponent(safePath)}`;
}

export function fetchAuthStatus(signal?: AbortSignal): Promise<AuthStatusResponse> {
  return fetchJsonWithTimeout<AuthStatusResponse>("/api/auth/status", {
    timeoutMs: 15_000,
    credentials: "include",
    signal,
  });
}

export async function logoutAuth(csrfToken: string | null): Promise<void> {
  const headers: Record<string, string> = {};
  if (csrfToken) headers["X-CSRF-Token"] = csrfToken;
  const response = await fetch(`${getApiBaseUrl()}/api/auth/logout`, {
    method: "POST",
    credentials: "include",
    headers,
  });
  if (!response.ok && response.status !== 204) {
    throw new Error(`Logout failed with status ${response.status}`);
  }
}

export function fetchMyRepos(signal?: AbortSignal): Promise<GitHubRepoListResponse> {
  return fetchJsonWithTimeout<GitHubRepoListResponse>("/api/github/repos", {
    timeoutMs: 20_000,
    credentials: "include",
    signal,
  });
}

export function fetchRepoPulls(
  owner: string,
  repo: string,
  signal?: AbortSignal,
): Promise<GitHubPullListResponse> {
  const path = `/api/github/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/pulls?state=open`;
  return fetchJsonWithTimeout<GitHubPullListResponse>(path, {
    timeoutMs: 20_000,
    credentials: "include",
    signal,
  });
}

export async function publishReviewToGitHub(
  payload: PublishReviewRequest,
  csrfToken: string | null,
): Promise<PublishReviewResponse> {
  const headers: Record<string, string> = {
    Accept: "application/json",
    "Content-Type": "application/json",
  };
  if (csrfToken) headers["X-CSRF-Token"] = csrfToken;

  const response = await fetch(`${getApiBaseUrl()}/api/github/reviews/publish`, {
    method: "POST",
    credentials: "include",
    headers,
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    let message = `Publish failed with status ${response.status}`;
    try {
      const data = (await response.json()) as { error?: { message?: string } };
      if (data.error?.message) message = data.error.message;
    } catch {
      // Keep fallback message when error response is not JSON.
    }
    throw new Error(message);
  }
  return (await response.json()) as PublishReviewResponse;
}
