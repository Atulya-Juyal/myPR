import { describe, expect, it } from "vitest";
import { INITIAL_REVIEW_STATE, type ReviewState } from "@/hooks/useReviewStream";
import { buildJsonReport, buildMarkdownReport } from "@/lib/export";

const populated: ReviewState = {
  ...INITIAL_REVIEW_STATE,
  lifecycle: "completed",
  runId: "run-xyz",
  prRef: "acme/api#12",
  promptVersion: "v1",
  metadata: {
    pr_ref: "acme/api#12",
    url: "https://github.com/acme/api/pull/12",
    title: "Fix login query",
    description: "",
    author: "dev",
    repo: "acme/api",
    number: 12,
    base_ref: "main",
    head_ref: "fix/sql",
    head_sha: "abc",
    additions: 5,
    deletions: 2,
    changed_files: 2,
    is_sample: false,
    sample_id: null,
  },
  summary: {
    verdict: "REQUEST_CHANGES",
    risk_score: 90,
    executive_summary: "Critical SQL injection found.",
    top_blockers: ["SQL injection in login.py"],
    recommended_next_steps: ["Parameterize SQL queries."],
    severity_counts: { critical: 1 },
    category_counts: { security: 1 },
  },
  findings: [
    {
      id: "f1",
      file_path: "app/login.py",
      hunk_header: "",
      line_start: 10,
      line_end: 10,
      side: "RIGHT",
      severity: "critical",
      category: "security",
      title: "SQL injection",
      explanation: "Do not interpolate user input into SQL.",
      evidence_snippet: "",
      suggested_patch: "cursor.execute('SELECT * FROM users WHERE email = %s', (email,))",
      confidence: 0.96,
      is_file_level: false,
    },
  ],
  skippedFiles: [
    {
      path: "uv.lock",
      status: "modified",
      reason: "Lockfile skipped",
      additions: 100,
      deletions: 10,
    },
  ],
};

describe("export helpers", () => {
  it("generates Markdown and JSON reports with findings, patches, and skipped files", () => {
    const md = buildMarkdownReport(populated);
    expect(md).toContain("# myPR Review — Fix login query (acme/api#12)");
    expect(md).toContain("REQUEST_CHANGES");
    expect(md).toContain("[CRITICAL] SQL injection (Security)");
    expect(md).toContain("cursor.execute");
    expect(md).toContain("`uv.lock` — Lockfile skipped");

    const parsed = JSON.parse(buildJsonReport(populated)) as {
      run_id: string;
      findings: unknown[];
      skipped_files: unknown[];
    };
    expect(parsed.run_id).toBe("run-xyz");
    expect(parsed.findings).toHaveLength(1);
    expect(parsed.skipped_files).toHaveLength(1);
  });
});
