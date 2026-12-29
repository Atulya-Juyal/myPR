import { expect, test } from "@playwright/test";

const SAMPLE_LIST = {
  samples: [
    {
      id: "auth-sql-injection",
      title: "Auth & SQL Injection",
      subtitle: "FastAPI login handler with SQLi and forged JWT acceptance",
      repo: "acme/cloud-billing",
      number: 184,
      languages: ["python"],
      tags: ["security", "sql-injection"],
      changed_files: 3,
      additions: 35,
      deletions: 9,
      estimated_seconds: 12,
    },
  ],
};

function buildMockSseBody(): string {
  const events = [
    {
      event_id: "e1",
      run_id: "run-e2e-1",
      timestamp: "2026-12-29T00:00:00Z",
      type: "run.started",
      payload: {
        pr_ref: "acme/cloud-billing#184",
        is_sample: true,
        cache_hit: false,
        prompt_version: "v1",
        trace_url: null,
      },
    },
    {
      event_id: "e2",
      run_id: "run-e2e-1",
      timestamp: "2026-12-29T00:00:01Z",
      type: "pr.metadata",
      payload: {
        pr_ref: "acme/cloud-billing#184",
        url: null,
        title: "feat(auth): add fast email login",
        description: "Demo PR",
        author: "jchen-dev",
        repo: "acme/cloud-billing",
        number: 184,
        base_ref: "main",
        head_ref: "feat/auth",
        head_sha: "abc123",
        additions: 35,
        deletions: 9,
        changed_files: 2,
        is_sample: true,
        sample_id: "auth-sql-injection",
      },
    },
    {
      event_id: "e3",
      run_id: "run-e2e-1",
      timestamp: "2026-12-29T00:00:01Z",
      type: "diff.parsed",
      payload: {
        files: [
          {
            path: "app/auth/login.py",
            previous_path: null,
            status: "modified",
            language: "python",
            additions: 2,
            deletions: 0,
            risk_score: 92,
            hunks: [
              {
                header: "@@ -1,1 +1,3 @@",
                old_start: 1,
                old_count: 1,
                new_start: 1,
                new_count: 3,
                lines: [
                  {
                    kind: "context",
                    content: "def login(email: str):",
                    old_line: 1,
                    new_line: 1,
                    no_newline_at_eof: false,
                  },
                  {
                    kind: "addition",
                    content: "    query = f\"SELECT * FROM users WHERE email = '{email}'\"",
                    old_line: null,
                    new_line: 2,
                    no_newline_at_eof: false,
                  },
                  {
                    kind: "addition",
                    content: "    return conn.execute(query).fetchone()",
                    old_line: null,
                    new_line: 3,
                    no_newline_at_eof: false,
                  },
                ],
              },
            ],
          },
        ],
        skipped_files: [
          {
            path: "uv.lock",
            status: "modified",
            reason: "Lockfile skipped to focus review on source changes",
            additions: 4,
            deletions: 0,
          },
        ],
        truncated: false,
        truncation_reason: null,
      },
    },
    {
      event_id: "e4",
      run_id: "run-e2e-1",
      timestamp: "2026-12-29T00:00:02Z",
      type: "finding.created",
      payload: {
        id: "f-sqli-1",
        file_path: "app/auth/login.py",
        hunk_header: "@@ -1,1 +1,3 @@",
        line_start: 2,
        line_end: 2,
        side: "RIGHT",
        severity: "critical",
        category: "security",
        title: "SQL injection via f-string interpolation",
        explanation: "Use parameterized query placeholders instead of interpolating email.",
        evidence_snippet: "",
        suggested_patch: "    return conn.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()",
        confidence: 0.98,
        is_file_level: false,
      },
    },
    {
      event_id: "e5",
      run_id: "run-e2e-1",
      timestamp: "2026-12-29T00:00:02Z",
      type: "file.status",
      payload: {
        file_path: "app/auth/login.py",
        status: "done",
        findings_count: 1,
        duration_ms: 420,
        error_code: null,
        error_message: null,
      },
    },
    {
      event_id: "e6",
      run_id: "run-e2e-1",
      timestamp: "2026-12-29T00:00:03Z",
      type: "summary.created",
      payload: {
        verdict: "REQUEST_CHANGES",
        risk_score: 92,
        executive_summary: "Critical SQL injection detected in login handler.",
        top_blockers: ["SQL injection in app/auth/login.py"],
        recommended_next_steps: ["Switch to parameterized queries."],
        severity_counts: { critical: 1 },
        category_counts: { security: 1 },
      },
    },
    {
      event_id: "e7",
      run_id: "run-e2e-1",
      timestamp: "2026-12-29T00:00:03Z",
      type: "run.completed",
      payload: {
        duration_ms: 1200,
        files_reviewed: 1,
        files_skipped: 1,
        findings_count: 1,
        dropped_invalid_anchors: 0,
        partial_failures: 0,
        token_usage: { input_tokens: 100, output_tokens: 40, total_tokens: 140 },
        cache_hit: false,
      },
    },
  ];

  return events.map((ev) => `id: ${ev.event_id}\nevent: ${ev.type}\ndata: ${JSON.stringify(ev)}\n\n`).join("");
}

test("validates invalid URL, streams sample PR findings, filters, and exports", async ({ page }) => {
  await page.route("**/api/health", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        status: "ok",
        service: "pr-lens-backend",
        version: "0.1.0",
        environment: "test",
      }),
    });
  });

  await page.route("**/api/auth/status", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        enabled: false,
        authenticated: false,
        user: null,
        csrf_token: null,
        app_install_url: null,
      }),
    });
  });

  await page.route("**/api/samples", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(SAMPLE_LIST),
    });
  });

  await page.route("**/api/reviews/stream", async (route) => {
    await route.fulfill({
      status: 200,
      headers: {
        "content-type": "text/event-stream; charset=utf-8",
        "cache-control": "no-cache",
      },
      body: buildMockSseBody(),
    });
  });

  await page.goto("/");
  await expect(page.getByText("Engine ready")).toBeVisible();
  await expect(page.getByText("Auth & SQL Injection")).toBeVisible();

  // Invalid URL shows inline error without leaving landing page.
  await page.getByLabel("GitHub Pull Request URL").fill("https://evil.com/org/repo/pull/1");
  await page.getByRole("button", { name: "Run Review" }).click();
  await expect(page.locator("#pr-url-error")).toContainText(/github\.com/i);

  // Pick curated sample PR and verify full streamed 3-pane workbench.
  await page.getByRole("link", { name: /Auth & SQL Injection/i }).click();
  await expect(page).toHaveURL(/\/review\?sample=auth-sql-injection/);
  const mainPane = page.locator("main");
  await expect(mainPane.getByText("feat(auth): add fast email login")).toBeVisible();
  await expect(mainPane.getByText("SQL injection via f-string interpolation")).toBeVisible();
  await expect(page.getByText("Request changes")).toBeVisible();
  await expect(page.getByText("92/100")).toBeVisible();

  // Theme toggle switches between light (default) and dark cleanly.
  await expect(page.locator("html")).not.toHaveClass(/\bdark\b/);
  await page.getByRole("button", { name: "Toggle light and dark theme" }).click();
  await expect(page.locator("html")).toHaveClass(/\bdark\b/);
  await page.getByRole("button", { name: "Toggle light and dark theme" }).click();
  await expect(page.locator("html")).not.toHaveClass(/\bdark\b/);

  // Skipped files drawer opens cleanly.
  await page.getByRole("button", { name: /1 file skipped/i }).click();
  await expect(mainPane.getByText("Lockfile skipped to focus review on source changes")).toBeVisible();

  // Filter pill hides critical finding when toggled to Medium, restores when cleared.
  await page.getByRole("button", { name: /Medium\s*0/i }).click();
  await expect(mainPane.getByText("SQL injection via f-string interpolation")).toBeHidden();
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(mainPane.getByText("SQL injection via f-string interpolation")).toBeVisible();

  // Export menu opens and triggers Markdown download.
  await page.getByRole("button", { name: "Export" }).click();
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("menuitem", { name: /Download Markdown/i }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/\.md$/);

  // Reloading bookmarkable URL replays cleanly.
  await page.reload();
  await expect(page.locator("main").getByText("SQL injection via f-string interpolation")).toBeVisible();
});
