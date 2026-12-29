"use client";

import { Check, Copy, GitPullRequestDraft } from "lucide-react";
import { useState } from "react";
import { formatGitHubSuggestion } from "@/lib/diff-utils";

interface PatchBlockProps {
  patch: string;
  originalLines?: string[];
}

export function PatchBlock({ patch, originalLines = [] }: PatchBlockProps) {
  const [copiedMode, setCopiedMode] = useState<"patch" | "github" | null>(null);

  const copy = async (text: string, mode: "patch" | "github") => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedMode(mode);
      window.setTimeout(() => setCopiedMode(null), 1800);
    } catch {
      // Clipboard may be unavailable outside secure contexts.
    }
  };

  return (
    <div className="mt-2 overflow-hidden border border-border-strong bg-surface-raised">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border-subtle bg-patch-add-bg/60 px-3 py-1.5">
        <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-patch-add">
          Suggested patch
        </span>
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              void copy(patch, "patch");
            }}
            className="inline-flex cursor-pointer items-center gap-1 border border-border-strong bg-surface px-2 py-0.5 font-mono text-[11px] text-ink transition-colors hover:border-patch-add hover:text-patch-add"
          >
            {copiedMode === "patch" ? (
              <Check className="h-3 w-3 text-patch-add" aria-hidden="true" />
            ) : (
              <Copy className="h-3 w-3" aria-hidden="true" />
            )}
            {copiedMode === "patch" ? "Copied" : "Copy patch"}
          </button>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              void copy(formatGitHubSuggestion(patch), "github");
            }}
            className="inline-flex cursor-pointer items-center gap-1 border border-patch-add bg-patch-add-bg px-2 py-0.5 font-mono text-[11px] text-patch-add transition-colors hover:opacity-85"
          >
            {copiedMode === "github" ? (
              <Check className="h-3 w-3" aria-hidden="true" />
            ) : (
              <GitPullRequestDraft className="h-3 w-3" aria-hidden="true" />
            )}
            {copiedMode === "github" ? "Copied" : "GitHub suggestion"}
          </button>
        </div>
      </div>

      <div className="overflow-x-auto p-3 font-mono text-[12px] leading-relaxed">
        {originalLines.length > 0 &&
          originalLines.slice(0, 6).map((line, idx) => (
            <div
              key={`del-${idx}`}
              className="whitespace-pre bg-diff-del-bg px-2 py-0.5 text-diff-del-text"
            >
              - {line}
            </div>
          ))}
        {patch.split("\n").map((line, idx) => (
          <div
            key={`add-${idx}`}
            className="whitespace-pre bg-diff-add-bg px-2 py-0.5 text-diff-add-text"
          >
            + {line}
          </div>
        ))}
      </div>
    </div>
  );
}
