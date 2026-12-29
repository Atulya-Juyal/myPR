"use client";

import { ExternalLink, GitPullRequest, Loader2, Lock, RefreshCw, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { fetchMyRepos, fetchRepoPulls } from "@/lib/api";
import type { GitHubPullItem, GitHubRepoItem } from "@/lib/types";

interface PullsPaneProps {
  repo: GitHubRepoItem;
  onClose: () => void;
}

function PullsPane({ repo, onClose }: PullsPaneProps) {
  const [pulls, setPulls] = useState<GitHubPullItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchRepoPulls(repo.owner, repo.name, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        setPulls(res.pulls);
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (!controller.signal.aborted) {
          setError("Could not load open pull requests for this repository.");
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [repo.owner, repo.name]);

  return (
    <div className="flex min-h-0 flex-col bg-canvas md:col-span-7">
      <div className="flex items-center justify-between border-b border-border-subtle bg-surface px-4 py-2.5 font-mono text-[11px] text-ink-subtle">
        <span>{repo.full_name} · Open PRs</span>
        <span className="tabular-nums">{loading ? "…" : pulls.length}</span>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto p-3">
        {loading && (
          <div className="flex items-center justify-center gap-2 p-8 font-mono text-xs text-ink-subtle">
            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            <span>Loading pull requests…</span>
          </div>
        )}
        {error && <p className="p-3 text-xs text-sev-critical">{error}</p>}
        {!loading && !error && pulls.length === 0 && (
          <p className="border border-border-subtle bg-surface p-5 text-center font-mono text-xs text-ink-subtle">
            No open pull requests in {repo.full_name}.
          </p>
        )}
        {!loading && !error && pulls.length > 0 && (
          <div className="flex flex-col gap-2">
            {pulls.map((pr) => (
              <Link
                key={pr.number}
                href={`/review?url=${encodeURIComponent(pr.html_url)}`}
                onClick={onClose}
                className="flex flex-col gap-1.5 border border-border-strong bg-surface-raised p-3.5 no-underline transition-colors hover:border-blueline"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 font-mono text-[11px] font-semibold text-blueline tabular-nums">
                    <GitPullRequest className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>#{pr.number}</span>
                  </span>
                  {pr.draft && (
                    <span className="check-stamp border-border-subtle bg-canvas px-1.5 py-0.5 font-mono text-[9px] font-semibold text-ink-subtle">
                      DRAFT
                    </span>
                  )}
                </div>
                <p className="font-display text-[19px] font-bold leading-snug text-ink">
                  {pr.title}
                </p>
                <p className="font-mono text-[11px] text-ink-subtle">
                  by {pr.author} · {pr.head_ref} → {pr.base_ref}
                </p>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

interface DrawerContentProps {
  onClose: () => void;
  appInstallUrl: string | null;
  onRefresh: () => void;
}

function RepoPrDrawerContent({ onClose, appInstallUrl, onRefresh }: DrawerContentProps) {
  const [repos, setRepos] = useState<GitHubRepoItem[]>([]);
  const [reposLoading, setReposLoading] = useState(true);
  const [reposError, setReposError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [selectedRepo, setSelectedRepo] = useState<GitHubRepoItem | null>(null);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  useEffect(() => {
    const controller = new AbortController();
    fetchMyRepos(controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        setRepos(res.repos);
        setSelectedRepo(res.repos[0] ?? null);
        setReposLoading(false);
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (!controller.signal.aborted) {
          setReposError("Could not load your GitHub repositories.");
          setReposLoading(false);
        }
      });
    return () => controller.abort();
  }, []);

  const filteredRepos = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return repos;
    return repos.filter((r) => r.full_name.toLowerCase().includes(q));
  }, [repos, query]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="repo-pr-drawer-title"
      onClick={onClose}
    >
      <div
        className="flex h-[min(640px,88vh)] w-full max-w-4xl flex-col border border-border-strong bg-surface"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-border-strong px-5 py-3.5">
          <h2
            id="repo-pr-drawer-title"
            className="font-display text-[22px] font-bold leading-none text-ink"
          >
            Your GitHub repositories
          </h2>
          <div className="flex items-center gap-2">
            {appInstallUrl && (
              <a
                href={appInstallUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 border border-border-strong bg-surface-raised px-2.5 py-1.5 font-mono text-[11px] text-ink no-underline transition hover:border-blueline"
              >
                <span>Install App</span>
                <ExternalLink className="h-3 w-3" aria-hidden="true" />
              </a>
            )}
            <button
              type="button"
              onClick={onRefresh}
              aria-label="Refresh repositories"
              className="inline-flex cursor-pointer items-center border border-border-subtle bg-surface-raised p-1.5 text-ink-muted transition hover:border-border-strong hover:text-ink"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close repositories dialog"
              className="inline-flex cursor-pointer items-center border border-border-subtle bg-surface-raised p-1.5 text-ink-muted transition hover:border-border-strong hover:text-ink"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>

        <div className="grid min-h-0 flex-1 grid-cols-1 md:grid-cols-12">
          <div className="flex min-h-0 flex-col border-b border-border-strong bg-surface md:col-span-5 md:border-r md:border-b-0">
            <div className="border-b border-border-subtle p-3">
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter repositories…"
                aria-label="Filter GitHub repositories"
                className="w-full rounded-[1px] border border-border-strong bg-surface-raised px-3 py-1.5 font-mono text-xs text-ink placeholder:text-ink-subtle focus:border-blueline focus:outline-none"
              />
            </div>

            <div className="min-h-0 flex-1 overflow-y-auto">
              {reposLoading && (
                <div className="flex items-center justify-center gap-2 p-6 font-mono text-xs text-ink-subtle">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  <span>Loading repos…</span>
                </div>
              )}
              {reposError && <p className="p-4 text-xs text-sev-critical">{reposError}</p>}
              {!reposLoading && !reposError && filteredRepos.length === 0 && (
                <p className="p-4 font-mono text-xs text-ink-subtle">No matching repositories.</p>
              )}
              {!reposLoading &&
                !reposError &&
                filteredRepos.map((repo) => {
                  const active = selectedRepo?.id === repo.id;
                  return (
                    <button
                      key={repo.id}
                      type="button"
                      onClick={() => setSelectedRepo(repo)}
                      className={`flex w-full cursor-pointer flex-col gap-1 border-b border-border-subtle px-4 py-3 text-left transition-colors ${
                        active ? "bg-blueline-bg text-ink" : "hover:bg-canvas"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-mono text-[12px] font-semibold text-ink">
                          {repo.full_name}
                        </span>
                        {repo.private && (
                          <span className="check-stamp inline-flex shrink-0 items-center gap-1 border-sev-high bg-sev-high-bg px-1.5 py-0.5 font-mono text-[9px] font-semibold text-sev-high">
                            <Lock className="h-2.5 w-2.5" aria-hidden="true" />
                            PRIVATE
                          </span>
                        )}
                      </div>
                      {repo.description && (
                        <span className="line-clamp-1 text-[11px] text-ink-subtle">
                          {repo.description}
                        </span>
                      )}
                    </button>
                  );
                })}
            </div>
          </div>

          {selectedRepo ? (
            <PullsPane key={selectedRepo.id} repo={selectedRepo} onClose={onClose} />
          ) : (
            <div className="flex items-center justify-center bg-canvas p-8 font-mono text-xs text-ink-subtle md:col-span-7">
              Select a repository to inspect open pull requests.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

interface RepoPrDrawerProps {
  open: boolean;
  onClose: () => void;
  appInstallUrl: string | null;
}

export function RepoPrDrawer({ open, onClose, appInstallUrl }: RepoPrDrawerProps) {
  const [reloadNonce, setReloadNonce] = useState(0);
  if (!open) return null;
  return (
    <RepoPrDrawerContent
      key={reloadNonce}
      onClose={onClose}
      appInstallUrl={appInstallUrl}
      onRefresh={() => setReloadNonce((n) => n + 1)}
    />
  );
}
