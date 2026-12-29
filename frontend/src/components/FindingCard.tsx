"use client";

import { ChevronDown, ChevronRight } from "lucide-react";
import { useState } from "react";
import { PatchBlock } from "@/components/PatchBlock";
import { CATEGORY_LABELS, formatLineLabel, SEVERITY_STYLES } from "@/lib/diff-utils";
import type { Finding } from "@/lib/types";

interface FindingCardProps {
  finding: Finding;
  isFocused?: boolean;
  onFocus?: () => void;
  originalLines?: string[];
}

export function FindingCard({
  finding,
  isFocused = false,
  onFocus,
  originalLines = [],
}: FindingCardProps) {
  const [patchExpanded, setPatchExpanded] = useState(true);
  const sev = SEVERITY_STYLES[finding.severity];

  const surfaceTint =
    finding.severity === "critical"
      ? "border-sev-critical bg-sev-critical-bg/55"
      : finding.severity === "high" || finding.severity === "medium"
        ? "border-sev-high bg-sev-high-bg/55"
        : finding.severity === "low"
          ? "border-blueline bg-blueline-bg/55"
          : "border-border-strong bg-surface";

  return (
    <article
      id={`finding-${finding.id}`}
      tabIndex={-1}
      onClick={onFocus}
      className={`my-2.5 flex min-w-0 flex-col gap-2.5 border p-3.5 sm:p-4 transition-colors ${surfaceTint} ${
        isFocused ? "ring-2 ring-blueline" : ""
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`check-stamp px-2 py-0.5 font-mono text-[10px] font-semibold ${sev.badgeClass}`}
          >
            {sev.label}
          </span>
          <span className="font-mono text-[11px] text-ink-muted">
            {CATEGORY_LABELS[finding.category]} · {formatLineLabel(finding)}
          </span>
        </div>
        <span className="font-mono text-[11px] font-medium text-blueline tabular-nums">
          {Math.round(finding.confidence * 100)}% grounded
        </span>
      </div>

      <h4 className="font-display text-[20px] font-bold leading-snug tracking-tight text-ink">
        {finding.title}
      </h4>
      <p className="max-w-[70ch] text-[13px] leading-relaxed text-ink-muted">
        {finding.explanation}
      </p>

      {finding.evidence_snippet && (
        <pre className="overflow-x-auto border border-border-subtle bg-surface-raised px-3 py-2 font-mono text-[11px] leading-relaxed text-ink-muted">
          <code>{finding.evidence_snippet}</code>
        </pre>
      )}

      {finding.suggested_patch && (
        <div>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              setPatchExpanded((prev) => !prev);
            }}
            className="inline-flex cursor-pointer items-center gap-1 font-mono text-[11px] font-medium text-patch-add transition hover:opacity-80"
          >
            {patchExpanded ? (
              <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            {patchExpanded ? "Hide suggested patch" : "Show suggested patch"}
          </button>
          {patchExpanded && (
            <PatchBlock patch={finding.suggested_patch} originalLines={originalLines} />
          )}
        </div>
      )}
    </article>
  );
}
