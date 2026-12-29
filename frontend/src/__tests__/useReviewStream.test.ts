import { describe, expect, it } from "vitest";
import { INITIAL_REVIEW_STATE, reviewReducer } from "@/hooks/useReviewStream";
import type { Finding } from "@/lib/types";

const finding: Finding = {
  id: "f-1",
  file_path: "app/login.py",
  hunk_header: "@@ -1,1 +1,1 @@",
  line_start: 1,
  line_end: 1,
  side: "RIGHT",
  severity: "critical",
  category: "security",
  title: "SQL injection",
  explanation: "Parameterize query.",
  evidence_snippet: "",
  suggested_patch: "cursor.execute('SELECT 1 WHERE id = %s', (uid,))",
  confidence: 0.95,
  is_file_level: false,
};

describe("reviewReducer", () => {
  it("tracks lifecycle transitions, deduplicates findings, and preserves findings on error", () => {
    let state = reviewReducer(INITIAL_REVIEW_STATE, {
      type: "START",
      prRef: "acme/demo#1",
      isSample: true,
    });
    expect(state.lifecycle).toBe("connecting");

    state = reviewReducer(state, {
      type: "SSE_EVENT",
      event: {
        event_id: "e1",
        run_id: "r1",
        timestamp: "t",
        type: "run.started",
        payload: {
          pr_ref: "acme/demo#1",
          is_sample: true,
          cache_hit: false,
          prompt_version: "v1",
          trace_url: null,
        },
      },
    });
    expect(state.lifecycle).toBe("streaming");

    state = reviewReducer(state, {
      type: "SSE_EVENT",
      event: {
        event_id: "e2",
        run_id: "r1",
        timestamp: "t",
        type: "finding.created",
        payload: finding,
      },
    });
    // Duplicate id ignored
    state = reviewReducer(state, {
      type: "SSE_EVENT",
      event: {
        event_id: "e3",
        run_id: "r1",
        timestamp: "t",
        type: "finding.created",
        payload: finding,
      },
    });
    expect(state.findings).toHaveLength(1);

    // Error mid-stream preserves already-streamed findings
    state = reviewReducer(state, {
      type: "SSE_EVENT",
      event: {
        event_id: "e4",
        run_id: "r1",
        timestamp: "t",
        type: "run.error",
        payload: {
          code: "REVIEW_TIMEOUT",
          message: "Timed out",
          retryable: true,
          retry_after_seconds: null,
        },
      },
    });
    expect(state.lifecycle).toBe("error");
    expect(state.error?.code).toBe("REVIEW_TIMEOUT");
    expect(state.findings).toHaveLength(1);
  });

  it("handles cancellation cleanly", () => {
    const active = reviewReducer(INITIAL_REVIEW_STATE, {
      type: "START",
      prRef: "x",
      isSample: false,
    });
    const cancelled = reviewReducer(active, { type: "CANCEL" });
    expect(cancelled.lifecycle).toBe("cancelled");
  });
});
