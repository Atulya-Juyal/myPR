"use client";

import { AlertTriangle, RotateCcw } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import type { ErrorDetail } from "@/lib/types";

interface ErrorBannerProps {
  error: ErrorDetail;
  onRetry?: () => void;
  hasPartialFindings?: boolean;
}

const ERROR_HEADINGS: Partial<Record<ErrorDetail["code"], string>> = {
  APP_RATE_LIMITED: "Rate limit reached",
  GITHUB_RATE_LIMITED: "GitHub API rate limit reached",
  PR_NOT_FOUND: "Pull request not found",
  PR_ACCESS_DENIED: "Access denied",
  PR_EMPTY_DIFF: "Nothing reviewable in this PR",
  REVIEW_TIMEOUT: "Review timed out",
  LLM_QUOTA_EXCEEDED: "AI capacity temporarily exhausted",
};

function ErrorBannerInner({ error, onRetry, hasPartialFindings = false }: ErrorBannerProps) {
  const initialSeconds = error.retry_after_seconds ?? 0;
  const [countdown, setCountdown] = useState(initialSeconds > 0 ? Math.ceil(initialSeconds) : 0);

  useEffect(() => {
    if (countdown <= 0) return;
    const id = window.setInterval(() => {
      setCountdown((prev) => (prev > 1 ? prev - 1 : 0));
    }, 1000);
    return () => window.clearInterval(id);
  }, [countdown]);

  const heading = ERROR_HEADINGS[error.code] ?? "Review encountered an error";
  const showSampleHint =
    error.code === "GITHUB_RATE_LIMITED" ||
    error.code === "PR_NOT_FOUND" ||
    error.code === "PR_ACCESS_DENIED";

  return (
    <div
      role="alert"
      className="border border-sev-critical bg-sev-critical-bg p-4 text-sm text-ink"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex gap-3">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-sev-critical" aria-hidden="true" />
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-display text-[18px] font-bold leading-none text-ink">{heading}</h2>
              <span className="check-stamp border-sev-critical bg-surface px-1.5 py-0.5 font-mono text-[10px] font-semibold text-sev-critical">
                {error.code}
              </span>
            </div>
            <p className="mt-1.5 text-[13px] text-ink-muted">{error.message}</p>
            {hasPartialFindings && (
              <p className="mt-1 text-xs text-ink-subtle">
                Findings streamed before this interruption are preserved below.
              </p>
            )}
            {countdown > 0 && (
              <p className="mt-1.5 font-mono text-xs font-medium text-sev-high tabular-nums">
                Retry available in {countdown}s
              </p>
            )}
            {error.request_id && (
              <p className="mt-1 font-mono text-[11px] text-ink-subtle">
                Ref ID: {error.request_id}
              </p>
            )}
          </div>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          {onRetry && (
            <button
              type="button"
              disabled={countdown > 0}
              onClick={onRetry}
              className="inline-flex cursor-pointer items-center gap-1.5 border border-border-strong bg-surface px-3 py-1.5 font-mono text-xs text-ink transition hover:border-blueline disabled:cursor-not-allowed disabled:opacity-45"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              Retry
            </button>
          )}
          {showSampleHint && (
            <Link
              href="/review?sample=auth-sql-injection"
              className="inline-flex items-center border border-accent bg-accent px-3 py-1.5 text-xs font-semibold text-on-primary transition hover:bg-accent-hover"
            >
              Try Sample PR
            </Link>
          )}
        </div>
      </div>
    </div>
  );
}

export function ErrorBanner(props: ErrorBannerProps) {
  const resetKey = `${props.error.code}:${props.error.retry_after_seconds ?? 0}:${props.error.request_id ?? ""}`;
  return <ErrorBannerInner key={resetKey} {...props} />;
}
