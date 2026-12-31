"use client";

import {
  ArrowLeft,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  FileWarning,
  RefreshCw,
  Send,
  Square,
} from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { AuthMenu } from "@/components/AuthMenu";
import { useAuth } from "@/components/AuthProvider";
import { BackendStatusBadge } from "@/components/BackendStatusBadge";
import { BrandLogo } from "@/components/BrandLogo";
import { DiffViewer } from "@/components/DiffViewer";
import { ErrorBanner } from "@/components/ErrorBanner";
import { ExportMenu } from "@/components/ExportMenu";
import { FileTreeSidebar } from "@/components/FileTreeSidebar";
import { PrInputBar } from "@/components/PrInputBar";
import { PublishReviewModal } from "@/components/PublishReviewModal";
import { ReviewErrorBoundary } from "@/components/ReviewErrorBoundary";
import { ThemeToggle } from "@/components/ThemeToggle";
import { WorkbenchRightRail } from "@/components/WorkbenchRightRail";
import { useReviewStream } from "@/hooks/useReviewStream";
import { CATEGORY_LABELS, SEVERITY_ORDER, SEVERITY_STYLES, sortFindings } from "@/lib/diff-utils";
import type { Category, Finding, Severity } from "@/lib/types";
import { parseGitHubPrUrl } from "@/lib/validation";

function ReviewWorkspaceContent() {
  const searchParams = useSearchParams();
  const rawUrl = searchParams.get("url");
  const sampleId = searchParams.get("sample");

  const { state, start, cancel } = useReviewStream();
  const { status: authStatus } = useAuth();
  const [activeSeverities, setActiveSeverities] = useState<Set<Severity>>(new Set());
  const [activeCategory, setActiveCategory] = useState<Category | null>(null);
  const [activeFilePath, setActiveFilePath] = useState<string | null>(null);
  const [focusedFindingId, setFocusedFindingId] = useState<string | null>(null);
  const [skippedOpen, setSkippedOpen] = useState(false);
  const [publishOpen, setPublishOpen] = useState(false);

  const validUrl = useMemo(() => {
    if (!rawUrl) return null;
    const res = parseGitHubPrUrl(rawUrl);
    return res.ok ? res.value.canonical_url : null;
  }, [rawUrl]);

  const invalidUrlError = useMemo(() => {
    if (!rawUrl) return null;
    const res = parseGitHubPrUrl(rawUrl);
    return res.ok ? null : res.error;
  }, [rawUrl]);

  useEffect(() => {
    if (sampleId) {
      start({ sampleId });
    } else if (validUrl) {
      start({ prUrl: validUrl });
    }
  }, [sampleId, validUrl, start]);

  const severityCounts = useMemo(() => {
    const counts: Record<Severity, number> = {
      critical: 0,
      high: 0,
      medium: 0,
      low: 0,
      nit: 0,
    };
    for (const f of state.findings) counts[f.severity] += 1;
    return counts;
  }, [state.findings]);

  const categoryCounts = useMemo(() => {
    const counts: Partial<Record<Category, number>> = {};
    for (const f of state.findings) {
      counts[f.category] = (counts[f.category] ?? 0) + 1;
    }
    return counts;
  }, [state.findings]);

  const filteredFindings = useMemo(() => {
    const ordered = sortFindings(state.findings);
    return ordered.filter((f) => {
      if (activeSeverities.size > 0 && !activeSeverities.has(f.severity)) return false;
      if (activeCategory !== null && f.category !== activeCategory) return false;
      return true;
    });
  }, [state.findings, activeSeverities, activeCategory]);

  const findingsByFile = useMemo(() => {
    const map = new Map<string, Finding[]>();
    for (const f of filteredFindings) {
      const list = map.get(f.file_path) ?? [];
      list.push(f);
      map.set(f.file_path, list);
    }
    return map;
  }, [filteredFindings]);

  const scrollToFile = useCallback((path: string) => {
    setActiveFilePath(path);
    const el = document.getElementById(`file-${encodeURIComponent(path)}`);
    if (el && typeof el.scrollIntoView === "function") {
      el.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, []);

  const jumpToFinding = useCallback((finding: Finding) => {
    setFocusedFindingId(finding.id);
    setActiveFilePath(finding.file_path);
    const el = document.getElementById(`finding-${finding.id}`);
    if (el && typeof el.scrollIntoView === "function") {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable)
      ) {
        return;
      }
      if (e.key === "Escape") {
        setFocusedFindingId(null);
        return;
      }
      if (e.key !== "j" && e.key !== "k") return;
      if (filteredFindings.length === 0) return;

      e.preventDefault();
      const idx = filteredFindings.findIndex((f) => f.id === focusedFindingId);
      const nextIdx =
        e.key === "j"
          ? idx < filteredFindings.length - 1
            ? idx + 1
            : 0
          : idx > 0
            ? idx - 1
            : filteredFindings.length - 1;
      const nextFinding = filteredFindings[nextIdx];
      if (!nextFinding) return;
      jumpToFinding(nextFinding);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [filteredFindings, focusedFindingId, jumpToFinding]);

  const handleToggleSeverity = (severity: Severity) => {
    setActiveSeverities((prev) => {
      const next = new Set(prev);
      if (next.has(severity)) next.delete(severity);
      else next.add(severity);
      return next;
    });
  };

  const handleRerun = (skipCache: boolean) => {
    if (sampleId) start({ sampleId, skipCache });
    else if (validUrl) start({ prUrl: validUrl, skipCache });
  };

  const isActive = state.lifecycle === "connecting" || state.lifecycle === "streaming";
  const missingSource = !sampleId && !rawUrl;
  const presentCategories = (Object.keys(categoryCounts) as Category[]).sort();
  const hasFilters = activeSeverities.size > 0 || activeCategory !== null;
  const canPublish =
    authStatus.authenticated &&
    authStatus.user !== null &&
    state.metadata !== null &&
    !state.metadata.is_sample &&
    !isActive;

  return (
    <div className="flex min-h-screen flex-col bg-canvas text-ink">
      {/* Ruled Title-Block Command Bar */}
      <header className="sticky top-0 z-20 flex flex-col border-b border-border-strong bg-surface md:flex-row md:items-stretch md:justify-between">
        <div className="flex min-w-0 items-stretch">
          <Link
            href="/"
            className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap border-r border-border-subtle px-3.5 py-2.5 text-[12px] font-medium text-ink-muted no-underline transition-colors hover:bg-surface-raised hover:text-ink sm:px-4 sm:py-3"
          >
            <ArrowLeft className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>Launchpad</span>
          </Link>

          <div className="flex items-center gap-2 border-r border-border-subtle px-3.5 py-2.5 sm:px-4">
            <BrandLogo size="sm" />
            <span className="whitespace-nowrap font-display text-[20px] font-bold leading-none text-ink">
              myPR
            </span>
          </div>

          {state.prRef && (
            <span className="hidden items-center truncate border-r border-border-subtle px-4 font-mono text-[12px] text-ink sm:flex">
              {state.prRef}
            </span>
          )}
          {state.metadata && (
            <code className="hidden items-center px-4 font-mono text-[11px] text-ink-subtle xl:flex">
              {state.metadata.head_ref} → {state.metadata.base_ref}
            </code>
          )}
        </div>

        <div className="flex items-stretch justify-between border-t border-border-subtle md:justify-end md:border-t-0">
          <div className="flex items-center md:border-l md:border-border-subtle">
            <ThemeToggle />
          </div>

          {!missingSource && !invalidUrlError && (
            <div className="flex items-stretch border-l border-border-subtle">
              {isActive ? (
                <button
                  type="button"
                  onClick={cancel}
                  className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap bg-sev-critical-bg px-3 py-2 text-[12px] font-semibold text-sev-critical transition hover:opacity-85 sm:px-3.5"
                >
                  <Square className="h-3 w-3 shrink-0 fill-current" aria-hidden="true" />
                  <span>Cancel</span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => handleRerun(state.cacheHit)}
                  className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap px-3 py-2 text-[12px] font-medium text-ink transition-colors hover:bg-surface-raised sm:px-3.5"
                >
                  <RefreshCw className="h-3.5 w-3.5 shrink-0 text-ink-subtle" aria-hidden="true" />
                  <span>{state.cacheHit ? "Fresh run" : "Re-run"}</span>
                </button>
              )}
            </div>
          )}

          {canPublish && (
            <div className="flex items-stretch border-l border-border-subtle">
              <button
                type="button"
                onClick={() => setPublishOpen(true)}
                className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap bg-accent px-3 py-2 text-[12px] font-semibold text-on-primary transition hover:bg-accent-hover sm:px-3.5"
              >
                <Send className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>Publish</span>
              </button>
            </div>
          )}

          <div className="flex items-stretch border-l border-border-subtle">
            <ExportMenu state={state} />
          </div>

          <div className="flex items-center border-l border-border-subtle px-0 sm:px-1">
            <BackendStatusBadge />
          </div>
          <AuthMenu />
        </div>
      </header>

      {/* Missing / Invalid source states */}
      {(missingSource || invalidUrlError) && (
        <main className="mx-auto w-full max-w-2xl px-6 py-14">
          {missingSource ? (
            <div className="border border-border-strong bg-surface p-8 text-center">
              <h1 className="font-display text-[28px] font-bold text-ink">
                No pull request selected
              </h1>
              <p className="mt-2 text-sm text-ink-muted">
                Paste a public GitHub PR URL or return to the Launchpad to open a sample sheet.
              </p>
              <div className="mx-auto mt-6 max-w-xl">
                <PrInputBar />
              </div>
            </div>
          ) : (
            <ErrorBanner
              error={{
                code: "INVALID_PR_URL",
                message: invalidUrlError ?? "Invalid GitHub Pull Request URL.",
                retryable: false,
              }}
            />
          )}
        </main>
      )}

      {/* 3-Pane Check-Set Workbench */}
      {!missingSource && !invalidUrlError && (
        <div className="grid flex-1 grid-cols-1 lg:grid-cols-12">
          {/* Left Rail: Sheet Index & Dispatch Log */}
          <div className="lg:col-span-3 xl:col-span-2">
            <FileTreeSidebar
              state={state}
              findingsByFile={findingsByFile}
              activeFilePath={activeFilePath ?? state.files[0]?.path ?? null}
              onSelectFile={scrollToFile}
            />
          </div>

          {/* Center Pane: Ruled Diff Sheets & Redline Findings */}
          <main className="flex min-w-0 flex-col gap-5 border-b border-border-strong bg-canvas p-5 sm:p-6 lg:col-span-6 lg:border-r lg:border-b-0 xl:col-span-7">
            <div className="flex flex-col gap-3 border-b border-border-strong pb-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  {state.metadata?.is_sample && (
                    <span className="check-stamp border-blueline bg-blueline-bg px-2 py-0.5 font-mono text-[10px] font-semibold text-blueline">
                      SAMPLE PR
                    </span>
                  )}
                  {state.metadata && (
                    <span className="font-mono text-[12px] text-ink-subtle tabular-nums">
                      by {state.metadata.author} · +{state.metadata.additions} -
                      {state.metadata.deletions}
                    </span>
                  )}
                  {state.metadata?.url && (
                    <a
                      href={state.metadata.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 font-mono text-[12px] text-blueline underline underline-offset-2 hover:text-ink"
                    >
                      GitHub
                      <ExternalLink className="h-3 w-3" aria-hidden="true" />
                    </a>
                  )}
                </div>
                <span className="font-mono text-[11px] text-ink-subtle">j / k next finding</span>
              </div>

              <h1 className="font-display text-[30px] font-bold leading-[1.08] tracking-tight text-ink sm:text-[34px]">
                {state.metadata ? state.metadata.title : state.stageLabel || "Starting review…"}
              </h1>

              {/* Severity & Category Filter Stamps */}
              <div className="flex flex-wrap items-center gap-1.5">
                {SEVERITY_ORDER.map((sev) => {
                  const style = SEVERITY_STYLES[sev];
                  const count = severityCounts[sev];
                  const selected = activeSeverities.has(sev);
                  return (
                    <button
                      key={sev}
                      type="button"
                      aria-pressed={selected}
                      onClick={() => handleToggleSeverity(sev)}
                      className={`inline-flex cursor-pointer items-center gap-1.5 border px-2.5 py-1 font-mono text-[11px] font-medium tabular-nums transition-colors ${
                        selected
                          ? style.badgeClass
                          : count > 0
                            ? "border-border-strong bg-surface-raised text-ink hover:border-blueline"
                            : "border-border-subtle bg-surface text-ink-subtle hover:border-border-strong"
                      }`}
                    >
                      <span className={`h-2 w-2 ${style.dotClass}`} aria-hidden="true" />
                      <span>
                        {style.label} {count}
                      </span>
                    </button>
                  );
                })}

                {presentCategories.map((cat) => {
                  const selected = activeCategory === cat;
                  return (
                    <button
                      key={cat}
                      type="button"
                      aria-pressed={selected}
                      onClick={() => setActiveCategory(selected ? null : cat)}
                      className={`cursor-pointer border px-2.5 py-1 font-mono text-[11px] tabular-nums transition-colors ${
                        selected
                          ? "border-blueline bg-blueline-bg font-medium text-blueline"
                          : "border-border-subtle bg-surface text-ink-muted hover:border-border-strong"
                      }`}
                    >
                      {CATEGORY_LABELS[cat]} {categoryCounts[cat]}
                    </button>
                  );
                })}

                {hasFilters && (
                  <button
                    type="button"
                    onClick={() => {
                      setActiveSeverities(new Set());
                      setActiveCategory(null);
                    }}
                    className="cursor-pointer px-2 font-mono text-[11px] font-medium text-sev-critical underline underline-offset-2"
                  >
                    Clear filters
                  </button>
                )}

                {(state.truncated || state.skippedFiles.length > 0) && (
                  <button
                    type="button"
                    onClick={() => setSkippedOpen((prev) => !prev)}
                    className="ml-auto inline-flex cursor-pointer items-center gap-1.5 border border-border-strong bg-surface px-2.5 py-1 font-mono text-[11px] text-ink-muted transition hover:border-blueline hover:text-ink"
                  >
                    <FileWarning className="h-3.5 w-3.5 text-sev-high" aria-hidden="true" />
                    <span>
                      {state.skippedFiles.length} file
                      {state.skippedFiles.length === 1 ? "" : "s"} skipped
                    </span>
                    {skippedOpen ? (
                      <ChevronUp className="h-3 w-3" aria-hidden="true" />
                    ) : (
                      <ChevronDown className="h-3 w-3" aria-hidden="true" />
                    )}
                  </button>
                )}
              </div>

              {skippedOpen && (state.truncated || state.skippedFiles.length > 0) && (
                <div className="border border-border-strong bg-surface-raised p-3">
                  {state.truncationReason && (
                    <p className="mb-2 text-xs text-sev-high">{state.truncationReason}</p>
                  )}
                  <ul className="space-y-1.5">
                    {state.skippedFiles.map((sf) => (
                      <li
                        key={sf.path}
                        className="flex flex-wrap items-baseline justify-between gap-2 text-xs"
                      >
                        <code className="font-mono text-ink">{sf.path}</code>
                        <span className="text-ink-subtle">{sf.reason}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>

            {state.error && (
              <ErrorBanner
                error={state.error}
                onRetry={() => handleRerun(false)}
                hasPartialFindings={state.findings.length > 0}
              />
            )}

            {state.files.length === 0 && !state.error && (
              <div className="border border-border-strong bg-surface-raised p-8 text-center font-mono text-xs text-ink-subtle">
                {isActive ? "Fetching pull request sheets and triage plan…" : "Waiting for diff…"}
              </div>
            )}

            <div className="flex flex-col gap-5 pb-8">
              {state.files.map((file) => (
                <DiffViewer
                  key={file.path}
                  file={file}
                  statusInfo={state.fileStatuses[file.path]}
                  findings={findingsByFile.get(file.path) ?? []}
                  focusedFindingId={focusedFindingId}
                  onFocusFinding={setFocusedFindingId}
                />
              ))}
            </div>
          </main>

          {/* Right Rail: Sign-Off Panel */}
          <div className="lg:col-span-3">
            <WorkbenchRightRail
              state={state}
              findings={filteredFindings}
              focusedFindingId={focusedFindingId}
              onJumpToFinding={jumpToFinding}
            />
          </div>
        </div>
      )}
      {authStatus.user && (
        <PublishReviewModal
          open={publishOpen}
          state={state}
          reviewerLogin={authStatus.user.login}
          csrfToken={authStatus.csrf_token}
          onClose={() => setPublishOpen(false)}
        />
      )}
    </div>
  );
}

export default function ReviewPage() {
  return (
    <ReviewErrorBoundary>
      <Suspense
        fallback={
          <div className="min-h-screen bg-canvas p-10 font-mono text-xs text-ink-subtle">
            Loading review check-set…
          </div>
        }
      >
        <ReviewWorkspaceContent />
      </Suspense>
    </ReviewErrorBoundary>
  );
}
