"use client";

import { Check, Copy, ShieldAlert, ShieldCheck } from "lucide-react";
import { useState } from "react";
import type { ReviewState } from "@/hooks/useReviewStream";
import { SEVERITY_STYLES } from "@/lib/diff-utils";
import { buildMarkdownReport } from "@/lib/export";
import type { Finding, ReviewVerdict } from "@/lib/types";

const VERDICT_META: Record<ReviewVerdict, { label: string; className: string }> = {
  APPROVE: {
    label: "Approve",
    className: "border-patch-add bg-patch-add text-surface-raised",
  },
  COMMENT: {
    label: "Comment",
    className: "border-sev-high bg-sev-high text-surface-raised",
  },
  REQUEST_CHANGES: {
    label: "Request changes",
    className: "border-sev-critical bg-sev-critical text-on-primary",
  },
};

interface WorkbenchRightRailProps {
  state: ReviewState;
  findings: Finding[];
  focusedFindingId: string | null;
  onJumpToFinding: (finding: Finding) => void;
}

export function WorkbenchRightRail({
  state,
  findings,
  focusedFindingId,
  onJumpToFinding,
}: WorkbenchRightRailProps) {
  const [copied, setCopied] = useState(false);

  const summary = state.summary;
  const riskScore = summary?.risk_score ?? null;
  const verdict = summary ? VERDICT_META[summary.verdict] : null;
  const filledBlocks = riskScore !== null ? Math.round(riskScore / 10) : 0;

  const blockColor =
    riskScore !== null && riskScore >= 70
      ? "bg-sev-critical"
      : riskScore !== null && riskScore >= 40
        ? "bg-sev-high"
        : "bg-patch-add";

  const scoreTextClass =
    riskScore !== null && riskScore >= 70
      ? "text-sev-critical"
      : riskScore !== null && riskScore >= 40
        ? "text-sev-high"
        : "text-patch-add";

  const handleCopyMarkdown = async () => {
    try {
      await navigator.clipboard.writeText(buildMarkdownReport(state));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard may be unavailable outside secure contexts.
    }
  };

  return (
    <aside
      aria-label="Check-set sign-off and findings list"
      className="flex flex-col gap-6 bg-surface p-5 lg:sticky lg:top-[53px] lg:h-[calc(100vh-53px)] lg:overflow-y-auto"
    >
      {/* Stamped Risk Score Ledger Box (10-block drafting meter, zero radial rings) */}
      <section className="flex flex-col gap-4 border border-border-strong bg-surface-raised p-4">
        <div className="flex items-baseline justify-between gap-2 border-b border-border-subtle pb-2">
          <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-ink-subtle">
            Risk index
          </span>
          <span
            className={`font-display text-[36px] font-bold leading-none tabular-nums ${
              riskScore !== null ? scoreTextClass : "text-ink-subtle"
            }`}
          >
            {riskScore !== null ? (
              <>
                {riskScore}
                <span className="text-[20px] text-ink-subtle">/100</span>
              </>
            ) : (
              "—"
            )}
          </span>
        </div>

        {/* 10-cell flat drafting scale bar */}
        <div className="grid grid-cols-10 gap-1" aria-hidden="true">
          {Array.from({ length: 10 }, (_, idx) => (
            <span
              key={idx}
              className={`h-2.5 border ${
                idx < filledBlocks
                  ? `${blockColor} border-transparent`
                  : "border-border-subtle bg-canvas"
              }`}
            />
          ))}
        </div>

        <div className="flex flex-col gap-2 pt-1">
          {verdict ? (
            <div
              className={`flex w-full items-center justify-center gap-2 border px-4 py-2.5 text-[13px] font-semibold tracking-wide ${verdict.className}`}
            >
              {summary?.verdict === "APPROVE" ? (
                <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              ) : (
                <ShieldAlert className="h-4 w-4" aria-hidden="true" />
              )}
              <span>{verdict.label}</span>
            </div>
          ) : (
            <div className="flex w-full items-center justify-center border border-border-subtle bg-canvas px-4 py-2.5 font-mono text-[11px] uppercase tracking-wider text-ink-subtle">
              Pending verdict
            </div>
          )}

          <button
            type="button"
            disabled={!state.metadata && state.findings.length === 0}
            onClick={() => void handleCopyMarkdown()}
            className="inline-flex w-full cursor-pointer items-center justify-center gap-2 border border-border-strong bg-surface px-4 py-2 font-mono text-[11px] font-medium text-ink transition-colors hover:border-blueline disabled:cursor-not-allowed disabled:opacity-45"
          >
            {copied ? (
              <Check className="h-3.5 w-3.5 text-patch-add" aria-hidden="true" />
            ) : (
              <Copy className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>{copied ? "Copied Markdown" : "Copy review Markdown"}</span>
          </button>
        </div>
      </section>

      {/* Executive Summary */}
      <section className="flex flex-col gap-2">
        <h2 className="border-b border-border-subtle pb-1.5 font-mono text-[11px] font-semibold uppercase tracking-wider text-ink-subtle">
          Summary note
        </h2>
        <p className="text-[13px] leading-relaxed text-ink-muted">
          {summary
            ? summary.executive_summary
            : state.lifecycle === "completed"
              ? "Review complete."
              : "Synthesizing summary once file-level findings complete streaming."}
        </p>
        {summary && summary.top_blockers.length > 0 && (
          <ul className="space-y-1 pt-1">
            {summary.top_blockers.map((blocker, idx) => (
              <li key={idx} className="text-[12px] leading-snug text-sev-critical">
                — {blocker}
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Indexed Findings Jump List */}
      <section className="flex flex-col gap-2">
        <div className="flex items-center justify-between border-b border-border-subtle pb-1.5 font-mono text-[11px] font-semibold uppercase tracking-wider text-ink-subtle">
          <span className="tabular-nums">Findings ({findings.length})</span>
          <span>Jump</span>
        </div>

        {findings.length === 0 ? (
          <p className="border border-border-subtle bg-canvas px-3 py-3 font-mono text-[11px] text-ink-subtle">
            No findings match current filter.
          </p>
        ) : (
          <div className="flex flex-col border border-border-subtle bg-surface-raised">
            {findings.map((finding, idx) => {
              const sev = SEVERITY_STYLES[finding.severity];
              const shortName = finding.file_path.split("/").pop() ?? finding.file_path;
              const linePart = finding.line_start !== null ? `:${finding.line_start}` : "";
              const isFocused = focusedFindingId === finding.id;

              return (
                <button
                  key={finding.id}
                  type="button"
                  onClick={() => onJumpToFinding(finding)}
                  className={`flex w-full cursor-pointer flex-col gap-1 p-3 text-left transition-colors ${
                    idx < findings.length - 1 ? "border-b border-border-subtle" : ""
                  } ${
                    isFocused
                      ? "bg-blueline-bg"
                      : "hover:bg-canvas"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 font-mono text-[10px]">
                    <span className={`font-semibold uppercase tracking-wider ${sev.textClass}`}>
                      {sev.label}
                    </span>
                    <span className="truncate text-ink-subtle tabular-nums">
                      {shortName}
                      {linePart}
                    </span>
                  </div>
                  <span className="line-clamp-2 text-[13px] font-medium leading-snug text-ink">
                    {finding.title}
                  </span>
                </button>
              );
            })}
          </div>
        )}
      </section>
    </aside>
  );
}
