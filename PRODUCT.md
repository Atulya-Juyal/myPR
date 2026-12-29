# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Primary:** Software engineers pasting public GitHub Pull Request URLs to catch security bugs, race conditions, and logic flaws before merge, and hiring managers or technical reviewers evaluating the app's AI engineering craft via curated sample PRs.
- **Situation & Job:** Either clicking a sample PR for an immediate live demonstration (no GitHub setup or rate limits) or pasting a public PR URL to inspect line-by-line diffs, review risk/verdict, filter findings, and copy ready-to-apply patches or Markdown reports.

## Product Purpose

PR-Lens is an autonomous, read-only PR and code review sandbox that streams line-by-line AI code reviews over Server-Sent Events (SSE) using LangGraph and Gemini (`gemini-3.5-flash-lite` default). Success means a visitor immediately understands how the multi-stage pipeline works, completes a live review in seconds with zero setup friction, trusts every anchored finding, and leaves with copyable fixes or an exported report.

## Positioning

Unlike single-prompt diff summarizers that return unanchored wall-of-text comments, PR-Lens runs a parallelized LangGraph workflow with deterministic hunk-anchor verification: it skips noise files transparently, fans out per-file analysis with optional high-risk context enrichment, clamps or drops hallucinated line numbers before rendering, strips no-op patches, deduplicates overlaps, and streams every stage and finding live over SSE.

## Operating Context

- Desktop-first web browser alongside GitHub PR workflows, plus narrow/mobile viewports for demo viewing.
- Backend runs FastAPI (Python 3.12, `uv`, Docker on Render) with optional `GITHUB_TOKEN`, bounded in-memory TTL/LRU caching, per-IP rate limiting, and optional LangSmith tracing.
- Frontend runs Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS v4, `lucide-react`, and `shiki/bundle/web` (deployed on Vercel).
- Curated sample PRs execute live through the LangGraph + Gemini pipeline from local fixture diffs (`backend/data/samples/`) so demos avoid GitHub rate limits.

## Capabilities and Constraints

- **Must preserve:**
  - Strict public GitHub PR URL validation (`https://github.com/{owner}/{repo}/pull/{number}` only) and `GET /api/samples` / `GET /api/health` / `POST /api/reviews/stream` SSE contract.
  - All 4 curated sample PRs (`auth-sql-injection`, `async-race-resource-leak`, `ssrf-path-traversal`, `react-ts-state-edge-cases`).
  - Live streaming stages (`validating`, `fetching`, `triaging`, `analyzing`, `verifying`, `summarizing`, `completed`), live elapsed time, Cancel / Re-run / Fresh run controls, optional gated `LangSmith` link, cached indicator, and per-file partial failure isolation.
  - Unified diff view with dual old/new line numbers, syntax highlighting, inline anchored finding cards with confidence/severity/category/explanation, collapsible suggested patches with one-click copy and GitHub ```` ```suggestion ```` copy, file-level fallback notes, and skipped-files disclosure.
  - Severity and category multi-filtering, `j`/`k`/`Escape` keyboard navigation, client-side Markdown & JSON export, actionable error/rate-limit countdown banners preserving partial findings, and `localStorage`-persisted light/dark mode toggle.
  - Both `/` (Launchpad) and `/review` (Review Workbench) shareable URL routes (`?url=...` and `?sample=...`).
- **Constraints:**
  - Strictly read-only sandbox: no GitHub OAuth, no write access to post reviews directly to GitHub, no database or user accounts in MVP.
  - Existing backend, API schemas, SSE reducer logic (`useReviewStream.ts`, `sse.ts`, `api.ts`, `validation.ts`), Vitest unit tests, and Playwright E2E flows remain working.
- **Open/Undecided:**
  - Public deployment URLs (Vercel/Render) are not yet live.
  - Real `GEMINI_API_KEY` runs depend on local/deploy environment configuration.

## Brand Commitments

- **Product name:** PR-Lens (current version `v0.1.0`).
- **Voice:** Direct, technical, grounded, zero hype — names concrete bugs, exact lines, and coverage limits (skipped files, partial failures).
- **Binding requirement:** Keep both light and dark themes switchable.
- **Note on prior UI:** The existing Google Stitch optical-grid / sky-cyan UI is explicitly replaced by this redesign (treated as evidence and anti-reference, not a brand constraint).

## Evidence on Hand

- Four real, hunk-verified sample PR fixtures in `backend/data/samples/` (`auth-sql-injection`, `async-race-resource-leak`, `ssrf-path-traversal`, `react-ts-state-edge-cases`).
- Live SSE pipeline and deterministic unit/integration/E2E verification suites (`67` backend pytest, `16` frontend Vitest, `1` Playwright E2E).
- No customer testimonials, commercial pricing, or published benchmark claims — never fabricate them.

## Product Principles

1. **Prove the mechanism immediately.** Show real line-by-line review mechanics rather than generic marketing claims.
2. **Ground every claim in code.** Exact line anchors, real skipped-file reasons, and honest partial-failure disclosures earn developer trust.
3. **Zero-friction first review.** A visitor should be able to launch a live sample PR in one click or paste a URL with instant validation.
4. **Stay calm under density.** Diffs, patches, and severity counts must scan effortlessly across both long reviews and compact laptop viewports.
5. **Preserve control during streams.** Cancel, filter, jump by keyboard, copy fixes, and export reports without losing received work.

## Accessibility & Inclusion

- Keyboard-accessible controls, visible focus states, semantic landmarks, `j`/`k`/`Escape` finding navigation, and WCAG contrast (`>=4.5:1` body, `>=3:1` large text) in both light and dark themes.
