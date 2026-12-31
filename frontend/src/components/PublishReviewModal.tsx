"use client";

import { CheckCircle2, ExternalLink, Loader2, Send, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type { ReviewState } from "@/hooks/useReviewStream";
import { publishReviewToGitHub } from "@/lib/api";
import { SEVERITY_STYLES, sortFindings } from "@/lib/diff-utils";
import type { PublishReviewResponse, ReviewVerdict } from "@/lib/types";

interface PublishReviewModalContentProps {
  state: ReviewState;
  reviewerLogin: string;
  csrfToken: string | null;
  onClose: () => void;
}

const VERDICT_OPTIONS: { value: ReviewVerdict; label: string; hint: string }[] = [
  { value: "COMMENT", label: "Comment", hint: "Feedback without approval or block" },
  { value: "REQUEST_CHANGES", label: "Request changes", hint: "Flag blockers before merge" },
  { value: "APPROVE", label: "Approve", hint: "Sign off on this pull request" },
];

function buildInitialSummary(state: ReviewState): string {
  const exec = state.summary?.executive_summary?.trim();
  const blockers = state.summary?.top_blockers ?? [];
  if (exec && blockers.length > 0) {
    return `${exec}\n\nTop blockers:\n${blockers.map((b) => `- ${b}`).join("\n")}`;
  }
  if (exec) return exec;
  return `Automated code review for ${state.prRef ?? "this pull request"}.`;
}

function PublishReviewModalContent({
  state,
  reviewerLogin,
  csrfToken,
  onClose,
}: PublishReviewModalContentProps) {
  const orderedFindings = useMemo(() => sortFindings(state.findings), [state.findings]);
  const [verdict, setVerdict] = useState<ReviewVerdict>(state.summary?.verdict ?? "COMMENT");
  const [summary, setSummary] = useState<string>(() => buildInitialSummary(state));
  const [selectedIds, setSelectedIds] = useState<Set<string>>(
    () => new Set(orderedFindings.map((f) => f.id)),
  );
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PublishReviewResponse | null>(null);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !submitting) onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose, submitting]);

  const metadata = state.metadata;
  const isOwnPr =
    metadata !== null && metadata.author.toLowerCase() === reviewerLogin.toLowerCase();
  const selectedFindings = orderedFindings.filter((f) => selectedIds.has(f.id));
  const inlineCount = selectedFindings.filter(
    (f) => !f.is_file_level && f.line_start !== null,
  ).length;

  const toggleFinding = (id: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!metadata || !summary.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await publishReviewToGitHub(
        {
          repo: metadata.repo,
          pull_number: metadata.number,
          commit_id: metadata.head_sha || null,
          event: verdict,
          summary: summary.trim(),
          risk_score: state.summary?.risk_score ?? null,
          findings: selectedFindings.map((f) => ({
            id: f.id,
            file_path: f.file_path,
            line_start: f.line_start,
            line_end: f.line_end,
            side: f.side,
            severity: f.severity,
            category: f.category,
            title: f.title,
            explanation: f.explanation,
            suggested_patch: f.suggested_patch,
            is_file_level: f.is_file_level,
          })),
        },
        csrfToken,
      );
      setResult(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not publish review to GitHub.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="publish-review-title"
      onClick={() => {
        if (!submitting) onClose();
      }}
    >
      <div
        className="flex max-h-[90vh] w-full max-w-2xl flex-col border border-border-strong bg-surface"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-border-strong px-5 py-3.5">
          <div>
            <h2
              id="publish-review-title"
              className="font-display text-[22px] font-bold leading-none text-ink"
            >
              Publish review to GitHub
            </h2>
            {metadata && (
              <p className="mt-1 font-mono text-[11px] text-ink-subtle tabular-nums">
                {metadata.repo} #{metadata.number} · {metadata.head_sha.slice(0, 7)}
              </p>
            )}
          </div>
          <button
            type="button"
            disabled={submitting}
            onClick={onClose}
            aria-label="Close publish review dialog"
            className="inline-flex cursor-pointer items-center border border-border-subtle bg-surface-raised p-1.5 text-ink-muted transition hover:border-border-strong hover:text-ink disabled:opacity-45"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>

        {result ? (
          <div className="flex flex-col gap-4 p-6">
            <div className="flex items-start gap-3 border border-patch-add bg-patch-add-bg/60 p-4">
              <CheckCircle2
                className="mt-0.5 h-5 w-5 shrink-0 text-patch-add"
                aria-hidden="true"
              />
              <div className="flex flex-col gap-1">
                <p className="font-display text-[19px] font-bold text-ink">
                  Published as {result.event_posted.replace("_", " ")}
                </p>
                <p className="text-xs text-ink-muted">{result.message}</p>
                <p className="mt-1 font-mono text-[11px] text-ink-subtle tabular-nums">
                  {result.inline_comments_posted} inline comment
                  {result.inline_comments_posted === 1 ? "" : "s"}
                  {result.fallback_comments_count > 0
                    ? ` · ${result.fallback_comments_count} placed in summary`
                    : ""}
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2">
              <button
                type="button"
                onClick={onClose}
                className="cursor-pointer border border-border-strong bg-surface-raised px-4 py-2 font-mono text-[12px] text-ink transition hover:bg-canvas"
              >
                Close
              </button>
              <a
                href={result.html_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 border border-accent bg-accent px-4 py-2 font-mono text-[12px] font-semibold text-on-primary no-underline transition hover:bg-accent-hover"
              >
                <span>View review on GitHub</span>
                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
              </a>
            </div>
          </div>
        ) : (
          <form onSubmit={(e) => void handleSubmit(e)} className="flex min-h-0 flex-1 flex-col">
            <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-5">
              {/* Verdict selector */}
              <div className="flex flex-col gap-2">
                <span className="font-mono text-[11px] font-semibold uppercase tracking-wide text-ink-subtle">
                  Review verdict
                </span>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                  {VERDICT_OPTIONS.map((opt) => {
                    const active = verdict === opt.value;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        aria-pressed={active}
                        onClick={() => setVerdict(opt.value)}
                        className={`flex cursor-pointer flex-col gap-0.5 border p-2.5 text-left transition-colors ${
                          active
                            ? "border-blueline bg-blueline-bg text-ink"
                            : "border-border-subtle bg-surface-raised text-ink-muted hover:border-border-strong"
                        }`}
                      >
                        <span className="font-mono text-[12px] font-semibold text-ink">
                          {opt.label}
                        </span>
                        <span className="text-[11px] leading-snug text-ink-subtle">
                          {opt.hint}
                        </span>
                      </button>
                    );
                  })}
                </div>
                {isOwnPr && verdict !== "COMMENT" && (
                  <p className="border border-sev-high bg-sev-high-bg/50 px-3 py-1.5 font-mono text-[11px] text-sev-high">
                    This is your own pull request — GitHub will post it as COMMENT automatically.
                  </p>
                )}
              </div>

              {/* Editable summary */}
              <div className="flex flex-col gap-1.5">
                <label
                  htmlFor="publish-review-summary"
                  className="font-mono text-[11px] font-semibold uppercase tracking-wide text-ink-subtle"
                >
                  Summary comment
                </label>
                <textarea
                  id="publish-review-summary"
                  rows={4}
                  required
                  value={summary}
                  onChange={(e) => setSummary(e.target.value)}
                  className="w-full resize-y rounded-[1px] border border-border-strong bg-surface-raised px-3 py-2 font-mono text-[12px] text-ink focus:border-blueline focus:outline-none"
                />
              </div>

              {/* Findings checklist */}
              <div className="flex flex-col gap-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-[11px] font-semibold uppercase tracking-wide text-ink-subtle tabular-nums">
                    Findings to include ({selectedFindings.length}/{orderedFindings.length})
                  </span>
                  {orderedFindings.length > 0 && (
                    <div className="flex items-center gap-3 font-mono text-[11px]">
                      <button
                        type="button"
                        onClick={() => setSelectedIds(new Set(orderedFindings.map((f) => f.id)))}
                        className="cursor-pointer text-blueline underline underline-offset-2"
                      >
                        Select all
                      </button>
                      <button
                        type="button"
                        onClick={() => setSelectedIds(new Set())}
                        className="cursor-pointer text-ink-subtle underline underline-offset-2"
                      >
                        Clear all
                      </button>
                    </div>
                  )}
                </div>

                {orderedFindings.length === 0 ? (
                  <p className="border border-border-subtle bg-canvas px-3 py-3 font-mono text-[11px] text-ink-subtle">
                    No inline findings — only the summary comment and verdict will be posted.
                  </p>
                ) : (
                  <div className="max-h-56 divide-y divide-border-subtle overflow-y-auto border border-border-strong bg-canvas">
                    {orderedFindings.map((finding) => {
                      const checked = selectedIds.has(finding.id);
                      const style = SEVERITY_STYLES[finding.severity];
                      const hasPatch = Boolean(
                        finding.suggested_patch &&
                          finding.suggested_patch.trim() &&
                          !finding.is_file_level &&
                          finding.line_start !== null,
                      );
                      return (
                        <label
                          key={finding.id}
                          className="flex cursor-pointer items-start gap-2.5 px-3 py-2.5 transition-colors hover:bg-surface-raised"
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => toggleFinding(finding.id)}
                            className="mt-1 h-3.5 w-3.5 shrink-0 accent-[var(--blueline)]"
                          />
                          <div className="flex min-w-0 flex-1 flex-col gap-1">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span
                                className={`check-stamp px-1.5 py-0.5 font-mono text-[9px] font-semibold ${style.badgeClass}`}
                              >
                                {style.label.toUpperCase()}
                              </span>
                              <code className="truncate font-mono text-[10px] text-ink-subtle tabular-nums">
                                {finding.file_path}
                                {finding.line_start ? `:${finding.line_start}` : ""}
                              </code>
                              {hasPatch && (
                                <span className="check-stamp border-patch-add bg-patch-add-bg px-1.5 py-0.5 font-mono text-[9px] font-semibold text-patch-add">
                                  SUGGESTION
                                </span>
                              )}
                            </div>
                            <span className="text-xs font-medium text-ink">{finding.title}</span>
                          </div>
                        </label>
                      );
                    })}
                  </div>
                )}

                <p className="font-mono text-[11px] text-ink-subtle">
                  {inlineCount} inline comment{inlineCount === 1 ? "" : "s"} will attach to diff
                  lines. Suggested patches post as native GitHub suggestion blocks — apply them
                  directly inside GitHub with &ldquo;Commit suggestion&rdquo;.
                </p>
              </div>

              {error && (
                <p
                  role="alert"
                  className="border border-sev-critical bg-sev-critical-bg/60 px-3 py-2 text-xs text-sev-critical"
                >
                  {error}
                </p>
              )}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border-strong bg-surface-raised px-5 py-3">
              <span className="font-mono text-[11px] text-ink-subtle">
                Posting as @{reviewerLogin}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={submitting}
                  onClick={onClose}
                  className="cursor-pointer border border-border-strong bg-surface px-3.5 py-1.5 font-mono text-[12px] text-ink transition hover:bg-canvas disabled:opacity-45"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting || !summary.trim() || !metadata}
                  className="inline-flex cursor-pointer items-center gap-1.5 border border-accent bg-accent px-4 py-1.5 font-mono text-[12px] font-semibold text-on-primary transition hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {submitting ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                      <span>Publishing…</span>
                    </>
                  ) : (
                    <>
                      <Send className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Post review</span>
                    </>
                  )}
                </button>
              </div>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}

interface PublishReviewModalProps {
  open: boolean;
  state: ReviewState;
  reviewerLogin: string;
  csrfToken: string | null;
  onClose: () => void;
}

export function PublishReviewModal({
  open,
  state,
  reviewerLogin,
  csrfToken,
  onClose,
}: PublishReviewModalProps) {
  if (!open) return null;
  return (
    <PublishReviewModalContent
      key={state.runId ?? state.prRef ?? "publish"}
      state={state}
      reviewerLogin={reviewerLogin}
      csrfToken={csrfToken}
      onClose={onClose}
    />
  );
}
