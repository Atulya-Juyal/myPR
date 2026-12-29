"use client";

import { Check, Copy, Download, FileJson, FileText } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { ReviewState } from "@/hooks/useReviewStream";
import { buildJsonReport, buildMarkdownReport, triggerDownload } from "@/lib/export";

interface ExportMenuProps {
  state: ReviewState;
}

export function ExportMenu({ state }: ExportMenuProps) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const slug = (state.prRef ?? "mypr-review").replace(/[^a-zA-Z0-9_-]+/g, "-").toLowerCase();
  const disabled = !state.metadata && state.findings.length === 0;

  const handleCopyMarkdown = async () => {
    try {
      await navigator.clipboard.writeText(buildMarkdownReport(state));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard API may be blocked in insecure contexts.
    }
  };

  return (
    <div ref={containerRef} className="relative flex h-full items-stretch">
      <button
        type="button"
        disabled={disabled}
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        aria-haspopup="menu"
        className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap px-3 py-1.5 text-[12px] font-medium text-ink transition-colors hover:bg-surface-raised disabled:cursor-not-allowed disabled:opacity-45"
      >
        <Download className="h-3.5 w-3.5 text-ink-subtle" aria-hidden="true" />
        <span>Export</span>
      </button>

      {open && (
        <div
          role="menu"
          className="absolute top-full right-0 z-30 mt-1 w-52 border border-border-strong bg-surface-raised p-1"
        >
          <button
            type="button"
            role="menuitem"
            onClick={() => void handleCopyMarkdown()}
            className="flex w-full cursor-pointer items-center gap-2 px-2.5 py-2 text-left text-xs text-ink transition hover:bg-canvas"
          >
            {copied ? (
              <Check className="h-3.5 w-3.5 text-patch-add" aria-hidden="true" />
            ) : (
              <Copy className="h-3.5 w-3.5 text-ink-subtle" aria-hidden="true" />
            )}
            {copied ? "Copied Markdown" : "Copy Markdown report"}
          </button>
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              triggerDownload(
                `${slug}.md`,
                buildMarkdownReport(state),
                "text/markdown;charset=utf-8",
              );
              setOpen(false);
            }}
            className="flex w-full cursor-pointer items-center gap-2 px-2.5 py-2 text-left text-xs text-ink transition hover:bg-canvas"
          >
            <FileText className="h-3.5 w-3.5 text-ink-subtle" aria-hidden="true" />
            Download Markdown (.md)
          </button>
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              triggerDownload(
                `${slug}.json`,
                buildJsonReport(state),
                "application/json;charset=utf-8",
              );
              setOpen(false);
            }}
            className="flex w-full cursor-pointer items-center gap-2 px-2.5 py-2 text-left text-xs text-ink transition hover:bg-canvas"
          >
            <FileJson className="h-3.5 w-3.5 text-ink-subtle" aria-hidden="true" />
            Download JSON (.json)
          </button>
        </div>
      )}
    </div>
  );
}
