"use client";

import { RefreshCw } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { RegistrationMark } from "@/components/RegistrationMark";
import { fetchSamples } from "@/lib/api";
import type { SampleSummary } from "@/lib/types";

function stampForSample(sample: SampleSummary): { label: string; className: string } {
  const isSecurity = sample.tags.some((t) =>
    ["security", "sql-injection", "ssrf", "xss", "auth", "jwt"].includes(t.toLowerCase()),
  );
  if (isSecurity) {
    return {
      label: "SECURITY",
      className: "border-sev-critical text-sev-critical bg-sev-critical-bg/70",
    };
  }
  return {
    label: "REVIEW",
    className: "border-patch-add text-patch-add bg-patch-add-bg/70",
  };
}

function formatLanguageLabel(lang: string): string {
  const lower = lang.toLowerCase();
  if (lower === "tsx") return "TSX";
  if (lower === "jsx") return "JSX";
  if (lower === "ts" || lower === "typescript") return "TypeScript";
  if (lower === "js" || lower === "javascript") return "JavaScript";
  if (lower === "py" || lower === "python") return "Python";
  if (lower === "go") return "Go";
  if (lower === "rs" || lower === "rust") return "Rust";
  return lang.charAt(0).toUpperCase() + lang.slice(1);
}

export function SamplePrPicker() {
  const [samples, setSamples] = useState<SampleSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetchSamples(controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setSamples(res.samples);
          setLoading(false);
        }
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        if (!controller.signal.aborted) {
          setFailed(true);
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [attempt]);

  const handleRetry = () => {
    setLoading(true);
    setFailed(false);
    setAttempt((n) => n + 1);
  };

  if (loading) {
    return (
      <div className="grid grid-cols-1 border-t border-border-strong bg-surface sm:grid-cols-2 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <div
            key={i}
            className="h-44 animate-pulse border-b border-border-subtle p-5 sm:border-r lg:border-b-0"
          />
        ))}
      </div>
    );
  }

  if (failed) {
    return (
      <div className="flex flex-col items-start justify-between gap-3 border-t border-border-strong bg-surface px-6 py-5 sm:flex-row sm:items-center">
        <div>
          <p className="text-sm font-medium text-ink">Unable to load sample check-sheets.</p>
          <p className="mt-0.5 text-xs text-ink-subtle">
            If the backend sandbox is waking up, wait a few seconds and retry.
          </p>
        </div>
        <button
          type="button"
          onClick={handleRetry}
          className="inline-flex cursor-pointer items-center gap-2 border border-border-strong bg-surface-raised px-3.5 py-2 text-xs font-medium text-ink transition-colors hover:border-blueline"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className="relative grid grid-cols-1 border-t border-border-strong bg-surface sm:grid-cols-2 lg:grid-cols-4">
      <RegistrationMark className="absolute -top-[7px] -left-[7px] hidden sm:block" />
      <RegistrationMark className="absolute -top-[7px] -right-[7px] hidden sm:block" />

      {samples.map((sample, idx) => {
        const stamp = stampForSample(sample);
        const sheetNo = String(idx + 1).padStart(2, "0");
        const primaryLang = sample.languages[0] ?? "code";

        return (
          <Link
            key={sample.id}
            href={`/review?sample=${encodeURIComponent(sample.id)}`}
            className={`group flex flex-col justify-between gap-5 p-5 no-underline transition-colors hover:bg-surface-raised ${
              idx < samples.length - 1 ? "border-b border-border-subtle lg:border-b-0 lg:border-r" : ""
            } ${idx % 2 === 0 ? "sm:border-r sm:border-border-subtle" : ""} ${
              idx < 2 ? "sm:border-b sm:border-border-subtle lg:border-b-0" : ""
            }`}
          >
            <div>
              <div className="flex items-center justify-between gap-2 font-mono text-[11px] text-ink-subtle tabular-nums">
                <span>{sheetNo}</span>
                <span>~{sample.estimated_seconds}s</span>
              </div>

              <h2 className="mt-2 font-display text-[24px] font-bold leading-tight tracking-tight text-ink transition-colors group-hover:text-accent">
                {sample.title}
              </h2>

              <p className="mt-1 font-mono text-[12px] text-ink-muted">
                {sample.repo} #{sample.number}
              </p>

              <span className="mt-3 inline-block rounded-[1px] border border-border-subtle bg-canvas px-2 py-0.5 font-mono text-[11px] text-ink-muted">
                {formatLanguageLabel(primaryLang)}
              </span>
            </div>

            <div className="flex items-center justify-between gap-2 pt-2">
              <span className="font-mono text-[12px] font-medium tabular-nums">
                <span className="text-patch-add">+{sample.additions}</span>
                <span className="mx-1.5 text-ink-subtle">/</span>
                <span className="text-sev-critical">-{sample.deletions}</span>
              </span>

              <span
                className={`check-stamp px-2 py-0.5 font-mono text-[10px] font-semibold ${stamp.className}`}
              >
                {stamp.label}
              </span>
            </div>
          </Link>
        );
      })}
    </div>
  );
}
