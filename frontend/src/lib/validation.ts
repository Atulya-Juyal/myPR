import type { ParsedPrUrl } from "@/lib/types";

const OWNER_RE = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$/;
const REPO_RE = /^[A-Za-z0-9._-]{1,100}$/;
const PULL_PATH_RE = /^\/([^/]+)\/([^/]+)\/pull\/([1-9][0-9]*)\/?$/;

export type UrlValidationResult =
  | { ok: true; value: ParsedPrUrl }
  | { ok: false; error: string };

/**
 * Mirrors backend `parse_github_pr_url` validation rules strictly.
 */
export function parseGitHubPrUrl(rawUrl: string): UrlValidationResult {
  const cleaned = rawUrl.trim();
  if (!cleaned) {
    return { ok: false, error: "Pull request URL cannot be empty." };
  }
  if (/\s|\\/.test(cleaned)) {
    return { ok: false, error: "Pull request URL contains invalid characters." };
  }

  let parsed: URL;
  try {
    parsed = new URL(cleaned);
  } catch {
    return { ok: false, error: "Expected format: https://github.com/owner/repo/pull/123" };
  }

  if (parsed.protocol !== "https:") {
    return { ok: false, error: "Pull request URL must use https://github.com/." };
  }
  if (parsed.username || parsed.password) {
    return { ok: false, error: "Pull request URL must not include embedded credentials." };
  }
  if (parsed.port) {
    return { ok: false, error: "Pull request URL must not specify a custom port." };
  }
  if (parsed.hostname.toLowerCase() !== "github.com") {
    return { ok: false, error: "Only public github.com pull request URLs are supported." };
  }
  // WHATWG URL strips default `:443` on https URLs; reject explicit port in raw input too.
  const authority = cleaned.slice("https://".length).split("/", 1)[0] ?? "";
  if (authority.includes(":")) {
    return { ok: false, error: "Pull request URL must not specify a port." };
  }
  if (parsed.search || parsed.hash) {
    return {
      ok: false,
      error: "Please paste the base PR URL without query parameters or fragments.",
    };
  }

  // Note: browsers normalize `..` in `URL.pathname`, so also inspect raw path directly.
  const rawAfterHost = cleaned.slice("https://github.com".length);
  if (rawAfterHost.includes("..")) {
    return { ok: false, error: "Invalid GitHub repository name." };
  }

  const match = PULL_PATH_RE.exec(parsed.pathname);
  if (!match || !match[1] || !match[2] || !match[3]) {
    return { ok: false, error: "Expected format: https://github.com/owner/repo/pull/123" };
  }

  const owner = match[1];
  const repo = match[2];
  const pullNumber = Number(match[3]);

  if (!OWNER_RE.test(owner)) {
    return { ok: false, error: "Invalid GitHub owner or organization name." };
  }
  if (repo === "." || repo === ".." || !REPO_RE.test(repo)) {
    return { ok: false, error: "Invalid GitHub repository name." };
  }

  return {
    ok: true,
    value: {
      owner,
      repo,
      pull_number: pullNumber,
      pr_ref: `${owner}/${repo}#${pullNumber}`,
      canonical_url: `https://github.com/${owner}/${repo}/pull/${pullNumber}`,
    },
  };
}
