"use client";

import { useCallback, useEffect, useReducer, useRef } from "react";
import { streamReview } from "@/lib/sse";
import type {
  ErrorCode,
  ErrorDetail,
  FileAnalysisStatus,
  Finding,
  ParsedFile,
  PipelineStage,
  PRMetadata,
  PRSummary,
  SkippedFile,
  SSEEvent,
  TokenUsage,
} from "@/lib/types";

export type StreamLifecycle =
  | "idle"
  | "connecting"
  | "streaming"
  | "completed"
  | "cancelled"
  | "error";

export interface FileStatusInfo {
  status: FileAnalysisStatus;
  findingsCount: number;
  durationMs: number | null;
  errorCode: ErrorCode | null;
  errorMessage: string | null;
}

export interface ReviewCompletion {
  durationMs: number;
  filesReviewed: number;
  filesSkipped: number;
  findingsCount: number;
  droppedInvalidAnchors: number;
  partialFailures: number;
  tokenUsage: TokenUsage;
  cacheHit: boolean;
}

export interface ReviewState {
  lifecycle: StreamLifecycle;
  runId: string | null;
  prRef: string | null;
  isSample: boolean;
  cacheHit: boolean;
  traceUrl: string | null;
  promptVersion: string | null;
  stage: PipelineStage | null;
  stageLabel: string;
  progressPct: number;
  metadata: PRMetadata | null;
  files: ParsedFile[];
  skippedFiles: SkippedFile[];
  truncated: boolean;
  truncationReason: string | null;
  fileStatuses: Record<string, FileStatusInfo>;
  findings: Finding[];
  adjustedCount: number;
  summary: PRSummary | null;
  completion: ReviewCompletion | null;
  error: ErrorDetail | null;
}

export const INITIAL_REVIEW_STATE: ReviewState = {
  lifecycle: "idle",
  runId: null,
  prRef: null,
  isSample: false,
  cacheHit: false,
  traceUrl: null,
  promptVersion: null,
  stage: null,
  stageLabel: "",
  progressPct: 0,
  metadata: null,
  files: [],
  skippedFiles: [],
  truncated: false,
  truncationReason: null,
  fileStatuses: {},
  findings: [],
  adjustedCount: 0,
  summary: null,
  completion: null,
  error: null,
};

export type ReviewAction =
  | { type: "START"; prRef: string | null; isSample: boolean }
  | { type: "SSE_EVENT"; event: SSEEvent }
  | { type: "ERROR"; error: ErrorDetail }
  | { type: "CANCEL" }
  | { type: "RESET" };

export function reviewReducer(state: ReviewState, action: ReviewAction): ReviewState {
  switch (action.type) {
    case "RESET":
      return INITIAL_REVIEW_STATE;
    case "START":
      return {
        ...INITIAL_REVIEW_STATE,
        lifecycle: "connecting",
        prRef: action.prRef,
        isSample: action.isSample,
        stage: "validating",
        stageLabel: "Connecting to review engine…",
        progressPct: 4,
      };
    case "CANCEL":
      if (state.lifecycle === "completed" || state.lifecycle === "error") {
        return state;
      }
      return {
        ...state,
        lifecycle: "cancelled",
        stageLabel: "Review cancelled — received findings remain visible",
      };
    case "ERROR":
      return {
        ...state,
        lifecycle: "error",
        error: action.error,
      };
    case "SSE_EVENT": {
      const ev = action.event;
      switch (ev.type) {
        case "ping":
          return state;
        case "run.started":
          return {
            ...state,
            lifecycle: "streaming",
            runId: ev.run_id,
            prRef: ev.payload.pr_ref,
            isSample: ev.payload.is_sample,
            cacheHit: ev.payload.cache_hit,
            traceUrl: ev.payload.trace_url,
            promptVersion: ev.payload.prompt_version,
            progressPct: Math.max(state.progressPct, 6),
          };
        case "stage.changed":
          return {
            ...state,
            stage: ev.payload.stage,
            stageLabel: ev.payload.label,
            progressPct: Math.max(state.progressPct, ev.payload.progress_pct),
          };
        case "pr.metadata":
          return {
            ...state,
            metadata: ev.payload,
            prRef: ev.payload.pr_ref,
            isSample: ev.payload.is_sample,
          };
        case "diff.parsed": {
          const initialStatuses: Record<string, FileStatusInfo> = { ...state.fileStatuses };
          for (const f of ev.payload.files) {
            if (!initialStatuses[f.path]) {
              initialStatuses[f.path] = {
                status: "queued",
                findingsCount: 0,
                durationMs: null,
                errorCode: null,
                errorMessage: null,
              };
            }
          }
          for (const s of ev.payload.skipped_files) {
            initialStatuses[s.path] = {
              status: "skipped",
              findingsCount: 0,
              durationMs: null,
              errorCode: null,
              errorMessage: s.reason,
            };
          }
          return {
            ...state,
            files: ev.payload.files,
            skippedFiles: ev.payload.skipped_files,
            truncated: ev.payload.truncated,
            truncationReason: ev.payload.truncation_reason,
            fileStatuses: initialStatuses,
          };
        }
        case "file.status":
          return {
            ...state,
            fileStatuses: {
              ...state.fileStatuses,
              [ev.payload.file_path]: {
                status: ev.payload.status,
                findingsCount: ev.payload.findings_count,
                durationMs: ev.payload.duration_ms,
                errorCode: ev.payload.error_code,
                errorMessage: ev.payload.error_message,
              },
            },
          };
        case "finding.created": {
          if (state.findings.some((f) => f.id === ev.payload.id)) {
            return state;
          }
          return {
            ...state,
            findings: [...state.findings, ev.payload],
          };
        }
        case "finding.adjusted":
          return {
            ...state,
            adjustedCount: state.adjustedCount + 1,
          };
        case "summary.created":
          return {
            ...state,
            summary: ev.payload,
          };
        case "run.completed":
          return {
            ...state,
            lifecycle: "completed",
            stage: "completed",
            stageLabel: "Review complete",
            progressPct: 100,
            cacheHit: ev.payload.cache_hit,
            completion: {
              durationMs: ev.payload.duration_ms,
              filesReviewed: ev.payload.files_reviewed,
              filesSkipped: ev.payload.files_skipped,
              findingsCount: ev.payload.findings_count,
              droppedInvalidAnchors: ev.payload.dropped_invalid_anchors,
              partialFailures: ev.payload.partial_failures,
              tokenUsage: ev.payload.token_usage,
              cacheHit: ev.payload.cache_hit,
            },
          };
        case "run.error":
          return {
            ...state,
            lifecycle: "error",
            error: {
              code: ev.payload.code,
              message: ev.payload.message,
              retryable: ev.payload.retryable,
              retry_after_seconds: ev.payload.retry_after_seconds,
              request_id: ev.run_id,
            },
          };
        default:
          return state;
      }
    }
  }
}

export interface StartReviewOptions {
  prUrl?: string;
  sampleId?: string;
  skipCache?: boolean;
}

export function useReviewStream() {
  const [state, dispatch] = useReducer(reviewReducer, INITIAL_REVIEW_STATE);
  const abortRef = useRef<AbortController | null>(null);
  const generationRef = useRef(0);

  const cancel = useCallback(() => {
    generationRef.current += 1;
    abortRef.current?.abort();
    abortRef.current = null;
    dispatch({ type: "CANCEL" });
  }, []);

  const reset = useCallback(() => {
    generationRef.current += 1;
    abortRef.current?.abort();
    abortRef.current = null;
    dispatch({ type: "RESET" });
  }, []);

  const start = useCallback((options: StartReviewOptions) => {
    generationRef.current += 1;
    const myGen = generationRef.current;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    dispatch({
      type: "START",
      prRef: options.sampleId ?? options.prUrl ?? null,
      isSample: Boolean(options.sampleId),
    });

    void streamReview(
      {
        ...(options.prUrl ? { pr_url: options.prUrl } : {}),
        ...(options.sampleId ? { sample_id: options.sampleId } : {}),
        ...(options.skipCache ? { skip_cache: true } : {}),
      },
      controller.signal,
      {
        onEvent: (event) => {
          if (generationRef.current !== myGen) return;
          dispatch({ type: "SSE_EVENT", event });
        },
        onPreStreamError: (error) => {
          if (generationRef.current !== myGen) return;
          dispatch({ type: "ERROR", error });
        },
        onUnexpectedClose: () => {
          if (generationRef.current !== myGen) return;
          dispatch({
            type: "ERROR",
            error: {
              code: "INTERNAL_ERROR",
              message:
                "The live stream ended unexpectedly. Any findings already received are preserved below.",
              retryable: true,
            },
          });
        },
      },
    );
  }, []);

  useEffect(() => {
    return () => {
      generationRef.current += 1;
      abortRef.current?.abort();
    };
  }, []);

  return { state, start, cancel, reset };
}
