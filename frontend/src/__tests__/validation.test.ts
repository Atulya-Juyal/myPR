import { describe, expect, it } from "vitest";
import { parseGitHubPrUrl } from "@/lib/validation";

describe("parseGitHubPrUrl", () => {
  it("parses valid public GitHub PR URLs canonically", () => {
    const cases = [
      {
        input: "https://github.com/fastapi/fastapi/pull/1234",
        pr_ref: "fastapi/fastapi#1234",
        canonical_url: "https://github.com/fastapi/fastapi/pull/1234",
      },
      {
        input: "  https://github.com/org-1/my.repo_2/pull/42/  ",
        pr_ref: "org-1/my.repo_2#42",
        canonical_url: "https://github.com/org-1/my.repo_2/pull/42",
      },
    ];

    for (const tc of cases) {
      const result = parseGitHubPrUrl(tc.input);
      expect(result.ok).toBe(true);
      if (result.ok) {
        expect(result.value.pr_ref).toBe(tc.pr_ref);
        expect(result.value.canonical_url).toBe(tc.canonical_url);
      }
    }
  });

  it("rejects invalid, non-GitHub, or unsafe URLs matching backend rules", () => {
    const invalid = [
      "",
      "http://github.com/owner/repo/pull/1",
      "https://evil.com/owner/repo/pull/1",
      "https://user:pass@github.com/owner/repo/pull/1",
      "https://github.com:443/owner/repo/pull/1",
      "https://github.com/owner/repo/pull/1?tab=files",
      "https://github.com/owner/repo/pull/1#discussion_r123",
      "https://github.com/owner/repo/issues/1",
      "https://github.com/owner/repo/pull/0",
      "https://github.com/owner/repo/pull/1/files",
      "https://github.com/owner/../pull/1",
      "https://github.com/-badowner/repo/pull/1",
      "https://github.com/owner/repo/pull/1\\extra",
      "https://127.0.0.1/owner/repo/pull/1",
    ];

    for (const url of invalid) {
      expect(parseGitHubPrUrl(url).ok, `Expected rejection for: ${url}`).toBe(false);
    }
  });
});
