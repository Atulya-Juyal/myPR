# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Primary:** Software engineers pasting GitHub Pull Request URLs (or signing in to pick their own public/private PRs) to catch security bugs, race conditions, and logic flaws before merge, and hiring managers or technical reviewers evaluating the app via zero-login curated sample PRs.
- **Situation & Job:** Either clicking a sample PR for an immediate live demonstration (no GitHub setup or rate limits), pasting a public PR URL, or signing in with GitHub to review private repos and publish batched inline review comments with native GitHub ```` ```suggestion ```` blocks.

## Product Purpose

myPR is an autonomous PR and code review workspace that streams line-by-line AI code reviews over Server-Sent Events (SSE) using LangGraph and Gemini (`gemini-3.5-flash-lite` default), with optional GitHub App login and batched PR review publishing. Success means a visitor immediately understands how the multi-stage pipeline works, completes a live review in seconds with zero setup friction, trusts every anchored finding, and can export reports or publish verified review suggestions straight back to GitHub.

## Positioning

Unlike single-prompt diff summarizers that return unanchored wall-of-text comments, myPR runs a parallelized LangGraph workflow with deterministic hunk-anchor verification: it skips noise files transparently, fans out per-file analysis, clamps or drops hallucinated line numbers before rendering, strips no-op patches, deduplicates overlaps, scopes caches per user for private repos, and streams every stage and finding live over SSE.

## Operating Context

- Desktop-first web browser alongside GitHub PR workflows, plus narrow/mobile viewports for demo viewing.
- Backend runs FastAPI (Python 3.12, `uv`, Docker on Render) with optional `GITHUB_TOKEN`, optional GitHub App OAuth + Supabase Postgres (SQLAlchemy asyncpg + Alembic + RLS), scoped TTL/LRU caching, per-IP rate limiting, keep-alive self-ping, and optional LangSmith tracing.
- Frontend runs Next.js 16 (App Router, `STATIC_EXPORT=true` on Render Static Site), React 19, TypeScript 5.9, Tailwind CSS v4, `lucide-react`, and `shiki`.
- Curated sample PRs execute live through the LangGraph + Gemini pipeline from local fixture diffs (`backend/data/samples/`) so demos avoid GitHub rate limits.

## Capabilities and Constraints

- **Core features:**
  - Strict public GitHub PR URL validation (`https://github.com/{owner}/{repo}/pull/{number}` only) and `GET /api/samples`, `GET /api/health`, `POST /api/reviews/stream` SSE contract.
  - All 4 curated sample PRs (`auth-sql-injection`, `async-race-resource-leak`, `ssrf-path-traversal`, `react-ts-state-edge-cases`).
  - Live streaming stages (`validating`, `fetching`, `triaging`, `analyzing`, `verifying`, `summarizing`, `completed`), live elapsed time, Cancel / Re-run / Fresh run controls, optional gated `LangSmith` link, cached indicator, and per-file partial failure isolation.
  - Unified diff view with dual old/new line numbers, syntax highlighting, inline anchored finding cards with confidence/severity/category/explanation, collapsible suggested patches with one-click copy and GitHub ```` ```suggestion ```` copy, file-level fallback notes, and skipped-files disclosure.
  - Severity and category multi-filtering, `j`/`k`/`Escape` keyboard navigation, client-side Markdown & JSON export, actionable error/rate-limit countdown banners preserving partial findings, and `localStorage`-persisted light/dark mode toggle.
  - Optional GitHub App OAuth login (`GET /api/auth/*`, `GET /api/github/repos`, `GET /api/github/repos/{owner}/{repo}/pulls`) with Fernet-encrypted tokens at rest, single-use DB CSRF state, automatic token refresh, and per-user cache isolation.
  - Optional batched review publishing (`POST /api/github/reviews/publish`, Option B) with verdict picker, finding toggles, native GitHub ```` ```suggestion ```` blocks, self-PR downgrade, and `422` stale-anchor fallback — no direct branch commits.
  - Both `/` (Launchpad) and `/review` (Review Workbench) shareable URL routes (`?url=...` and `?sample=...`).
- **Constraints:**
  - Zero-crash anonymous mode when `DATABASE_URL` / GitHub App env vars are unset.
  - No direct branch commits (`Contents: write` unused in G2 Option B) and no webhook bot (deferred beyond portfolio MVP).

## Brand Commitments

- **Product name:** myPR (current version `v0.1.0`).
- **Voice:** Direct, technical, grounded, zero hype — names concrete bugs, exact lines, and coverage limits (skipped files, partial failures).
- **Binding requirement:** Keep both light and dark themes switchable.

## Product Principles

1. **Prove the mechanism immediately.** Show real line-by-line review mechanics rather than generic marketing claims.
2. **Ground every claim in code.** Exact line anchors, real skipped-file reasons, and honest partial-failure disclosures earn developer trust.
3. **Zero-friction first review.** A visitor should be able to launch a live sample PR in one click or paste a URL with instant validation.
4. **Stay calm under density.** Diffs, patches, and severity counts must scan effortlessly across both long reviews and compact laptop viewports.
5. **Preserve control during streams.** Cancel, filter, jump by keyboard, copy fixes, export reports, and selectively publish findings without losing received work.

## Accessibility & Inclusion

- Keyboard-accessible controls, visible focus states, semantic landmarks, `j`/`k`/`Escape` finding navigation, and WCAG contrast (`>=4.5:1` body, `>=3:1` large text) in both light and dark themes.
