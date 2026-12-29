import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DiffViewer } from "@/components/DiffViewer";
import { ErrorBanner } from "@/components/ErrorBanner";
import type { Finding, ParsedFile } from "@/lib/types";

const file: ParsedFile = {
  path: "app/auth/login.py",
  previous_path: null,
  status: "modified",
  language: null,
  additions: 1,
  deletions: 0,
  risk_score: 85,
  hunks: [
    {
      header: "@@ -1,1 +1,2 @@",
      old_start: 1,
      old_count: 1,
      new_start: 1,
      new_count: 2,
      lines: [
        { kind: "context", content: "def login(email):", old_line: 1, new_line: 1, no_newline_at_eof: false },
        { kind: "addition", content: "    return query(email)", old_line: null, new_line: 2, no_newline_at_eof: false },
      ],
    },
  ],
};

const finding: Finding = {
  id: "f-sqli",
  file_path: "app/auth/login.py",
  hunk_header: "@@ -1,1 +1,2 @@",
  line_start: 2,
  line_end: 2,
  side: "RIGHT",
  severity: "critical",
  category: "security",
  title: "SQL injection risk",
  explanation: "Use parameterized query instead of interpolation.",
  evidence_snippet: "",
  suggested_patch: "    return safe_query(email)",
  confidence: 0.94,
  is_file_level: false,
};

describe("DiffViewer and ErrorBanner", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders inline FindingCard with toggleable patch and GitHub suggestion copy", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });

    render(
      <DiffViewer
        file={file}
        statusInfo={{ status: "done", findingsCount: 1, durationMs: 120, errorCode: null, errorMessage: null }}
        findings={[finding]}
        focusedFindingId={null}
        onFocusFinding={vi.fn()}
      />,
    );

    expect(screen.getByText("app/auth/login.py")).toBeInTheDocument();
    expect(screen.getByText("SQL injection risk")).toBeInTheDocument();
    expect(screen.getByText("Suggested patch")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "GitHub suggestion" }));
    await waitFor(() => {
      expect(writeText).toHaveBeenCalledWith("```suggestion\n    return safe_query(email)\n```");
    });

    fireEvent.click(screen.getByRole("button", { name: "Hide suggested patch" }));
    expect(screen.queryByText("Suggested patch")).not.toBeInTheDocument();
  });

  it("renders ErrorBanner with countdown and partial-findings notice", () => {
    render(
      <ErrorBanner
        error={{
          code: "GITHUB_RATE_LIMITED",
          message: "Rate limit hit.",
          retryable: true,
          retry_after_seconds: 12,
        }}
        onRetry={vi.fn()}
        hasPartialFindings
      />,
    );

    expect(screen.getByText("GitHub API rate limit reached")).toBeInTheDocument();
    expect(screen.getByText("Retry available in 12s")).toBeInTheDocument();
    expect(screen.getByText(/Findings streamed before this interruption/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeDisabled();
    expect(screen.getByRole("link", { name: "Try Sample PR" })).toBeInTheDocument();
  });
});
