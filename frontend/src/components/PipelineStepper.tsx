"use client";

import { Check, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import type { ReviewState } from "@/hooks/useReviewStream";
import type { PipelineStage } from "@/lib/types";

const STAGES: { key: PipelineStage; label: string }[] = [
  { key: "validating", label: "Validate" },
  { key: "fetching", label: "Fetch" },
  { key: "triaging", label: "Triage" },
  { key: "analyzing", label: "Analyze" },
  { key: "verifying", label: "Verify" },
  { key: "summarizing", label: "Patch" },
];

interface PipelineStepperProps {
  state: ReviewState;
}

export function PipelineStepper({ state }: PipelineStepperProps) {
  const isActive = state.lifecycle === "connecting" || state.lifecycle === "streaming";
  const [elapsedMs, setElapsedMs] = useState(0);

  useEffect(() => {
    if (!isActive) return;
    const start = Date.now();
    const id = window.setInterval(() => {
      setElapsedMs(Date.now() - start);
    }, 100);
    return () => window.clearInterval(id);
  }, [isActive, state.runId]);

  const stageOrder: PipelineStage[] = [
    "validating",
    "fetching",
    "triaging",
    "analyzing",
    "verifying",
    "summarizing",
    "completed",
  ];
  const currentIdx = state.stage ? stageOrder.indexOf(state.stage) : -1;
  const displaySeconds =
    state.completion !== null
      ? (state.completion.durationMs / 1000).toFixed(1)
      : (elapsedMs / 1000).toFixed(1);

  const statusText =
    state.lifecycle === "completed"
      ? "CHECK COMPLETE"
      : state.lifecycle === "error"
        ? "ERROR"
        : state.lifecycle === "cancelled"
          ? "CANCELLED"
          : (state.stageLabel || "RUNNING").toUpperCase();

  const statusClass =
    state.lifecycle === "completed"
      ? "text-patch-add"
      : state.lifecycle === "error"
        ? "text-sev-critical"
        : isActive
          ? "text-blueline"
          : "text-ink-muted";

  return (
    <section
      aria-label="Review pipeline progress"
      className="flex flex-col gap-3 border border-border-strong bg-surface-raised p-3.5"
    >
      <div className="flex items-center justify-between gap-2 border-b border-border-subtle pb-2">
        <span className={`inline-flex min-w-0 items-center gap-1.5 font-mono text-[10px] font-semibold tracking-wider ${statusClass}`}>
          {isActive ? (
            <Loader2 className="h-3 w-3 shrink-0 animate-spin" aria-hidden="true" />
          ) : (
            <span
              className={`h-2 w-2 shrink-0 ${
                state.lifecycle === "completed"
                  ? "bg-patch-add"
                  : state.lifecycle === "error"
                    ? "bg-sev-critical"
                    : "bg-ink-subtle"
              }`}
              aria-hidden="true"
            />
          )}
          <span className="truncate">{statusText}</span>
        </span>
        <span className="shrink-0 font-mono text-[11px] font-medium text-ink tabular-nums">
          {displaySeconds}s
        </span>
      </div>

      <ol className="space-y-1 font-mono text-[11px]">
        {STAGES.map((stage, idx) => {
          const isComplete =
            state.lifecycle === "completed" || (currentIdx >= 0 && idx < currentIdx);
          const isCurrent = isActive && idx === currentIdx;
          return (
            <li
              key={stage.key}
              className={`flex items-center justify-between ${
                isComplete
                  ? "text-ink"
                  : isCurrent
                    ? "font-semibold text-sev-critical"
                    : "text-ink-subtle"
              }`}
            >
              <span className="inline-flex items-center gap-2">
                <span className="text-ink-subtle tabular-nums">0{idx + 1}</span>
                <span>{stage.label}</span>
              </span>
              {isComplete ? (
                <Check className="h-3 w-3 text-patch-add" aria-hidden="true" />
              ) : isCurrent ? (
                <span className="h-2 w-2 animate-pulse bg-sev-critical" aria-hidden="true" />
              ) : (
                <span className="h-1.5 w-1.5 border border-border-subtle" aria-hidden="true" />
              )}
            </li>
          );
        })}
      </ol>

      <div className="h-1 w-full overflow-hidden bg-canvas">
        <div
          className={`h-full transition-all duration-300 ${
            state.lifecycle === "completed"
              ? "bg-patch-add"
              : state.lifecycle === "error"
                ? "bg-sev-critical"
                : "animate-rule-advance"
          }`}
          style={{ width: `${state.progressPct}%` }}
        />
      </div>

      <div className="flex items-center justify-between gap-2 font-mono text-[11px] text-ink-subtle tabular-nums">
        <span>
          {state.cacheHit ? "CACHED · " : ""}
          {state.completion && state.completion.tokenUsage.total_tokens > 0
            ? `${state.completion.tokenUsage.total_tokens.toLocaleString()} tok`
            : `${state.files.length} sheet${state.files.length === 1 ? "" : "s"}`}
        </span>
        {state.traceUrl ? (
          <a
            href={state.traceUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="text-blueline underline underline-offset-2 hover:text-ink"
          >
            LangSmith ↗
          </a>
        ) : (
          <span>{state.progressPct}%</span>
        )}
      </div>
    </section>
  );
}
