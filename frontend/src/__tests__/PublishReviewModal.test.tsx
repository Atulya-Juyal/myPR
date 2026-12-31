import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PublishReviewModal } from "@/components/PublishReviewModal";
import { INITIAL_REVIEW_STATE, type ReviewState } from "@/hooks/useReviewStream";

const MOCK_STATE: ReviewState = {
  ...INITIAL_REVIEW_STATE,
  lifecycle: "completed",
  runId: "run-g2-1",
  prRef: "octo/demo#5",
  metadata: {
    pr_ref: "octo/demo#5",
    url: "https://github.com/octo/demo/pull/5",
    title: "Fix login",
    description: "",
    author: "octo",
    repo: "octo/demo",
    number: 5,
    base_ref: "main",
    head_ref: "fix/login",
    head_sha: "abc123456789",
    additions: 10,
    deletions: 2,
    changed_files: 1,
    is_sample: false,
    sample_id: null,
  },
  summary: {
    verdict: "APPROVE",
    risk_score: 20,
    executive_summary: "Two small observations found.",
    top_blockers: [],
    recommended_next_steps: [],
    severity_counts: { high: 1, low: 1 },
    category_counts: { security: 1, maintainability: 1 },
  },
  findings: [
    {
      id: "f-keep",
      file_path: "app/auth.py",
      hunk_header: "@@ -1,2 +1,3 @@",
      line_start: 10,
      line_end: 10,
      side: "RIGHT",
      severity: "high",
      category: "security",
      title: "Validate redirect host",
      explanation: "Reject absolute external URLs.",
      evidence_snippet: "",
      suggested_patch: "if not url.startswith('/'): return '/'",
      confidence: 0.9,
      is_file_level: false,
    },
    {
      id: "f-drop",
      file_path: "app/utils.py",
      hunk_header: "@@ -1,2 +1,2 @@",
      line_start: 4,
      line_end: 4,
      side: "RIGHT",
      severity: "low",
      category: "maintainability",
      title: "Optional rename",
      explanation: "Consider a clearer helper name.",
      evidence_snippet: "",
      suggested_patch: null,
      confidence: 0.7,
      is_file_level: false,
    },
  ],
};

describe("PublishReviewModal", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("warns on own PR, omits unchecked findings, sends X-CSRF-Token, and shows result", async () => {
    let sentHeaders: Record<string, string> | undefined;
    let sentBody: Record<string, unknown> | undefined;

    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((_url: string, init?: RequestInit) => {
        sentHeaders = (init?.headers ?? {}) as Record<string, string>;
        sentBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        return Promise.resolve({
          ok: true,
          json: async () => ({
            review_id: 42,
            html_url: "https://github.com/octo/demo/pull/5#pullrequestreview-42",
            repo: "octo/demo",
            pull_number: 5,
            event_posted: "COMMENT",
            verdict_downgraded: true,
            inline_comments_posted: 0,
            fallback_comments_count: 1,
            commit_id: "abc123456789",
            message: "Review posted as COMMENT with fallback.",
          }),
        });
      }),
    );

    render(
      <PublishReviewModal
        open
        state={MOCK_STATE}
        reviewerLogin="octo"
        csrfToken="csrf-xyz"
        onClose={vi.fn()}
      />,
    );

    expect(screen.getByText(/This is your own pull request/i)).toBeInTheDocument();
    expect(screen.getByText("SUGGESTION")).toBeInTheDocument();

    // Uncheck the second finding before posting.
    const checkboxes = screen.getAllByRole("checkbox");
    expect(checkboxes).toHaveLength(2);
    const secondCheckbox = checkboxes[1];
    if (!secondCheckbox) throw new Error("Expected second checkbox");
    fireEvent.click(secondCheckbox);

    fireEvent.click(screen.getByRole("button", { name: /Post review/i }));

    await waitFor(() => {
      expect(screen.getByText(/Published as COMMENT/i)).toBeInTheDocument();
    });

    expect(sentHeaders?.["X-CSRF-Token"]).toBe("csrf-xyz");
    const findings = sentBody?.findings as Array<{ id: string }>;
    expect(findings).toHaveLength(1);
    expect(findings[0]?.id).toBe("f-keep");
    expect(screen.getByRole("link", { name: /View review on GitHub/i })).toHaveAttribute(
      "href",
      "https://github.com/octo/demo/pull/5#pullrequestreview-42",
    );
    expect(screen.getByText(/1 placed in summary/i)).toBeInTheDocument();
  });
});
