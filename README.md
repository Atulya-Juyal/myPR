<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./docs/banner-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="./docs/banner-light.svg" />
    <img alt="myPR — Line-by-line code review, verified against every hunk." src="./docs/banner-light.svg" width="100%" />
  </picture>
</p>

<p align="center">
  <a href="https://tinyurl.com/atulyajuyal-myPR"><img alt="Live Demo" src="https://img.shields.io/badge/LIVE_DEMO-tinyurl.com%2Fatulyajuyal--myPR-b91c22?style=flat-square" /></a>
  <a href="https://mypr-frontend.onrender.com/review?sample=auth-sql-injection"><img alt="Try Sample PR" src="https://img.shields.io/badge/TRY_SAMPLE_PR-no_login_required-0f6e4b?style=flat-square" /></a>
  <img alt="Python 3.12+" src="https://img.shields.io/badge/Python-3.12%2B-14181b?style=flat-square" />
  <img alt="Next.js 16" src="https://img.shields.io/badge/Next.js-16-14181b?style=flat-square" />
  <img alt="LangGraph" src="https://img.shields.io/badge/LangGraph-SSE_pipeline-1d4e82?style=flat-square" />
  <img alt="PostgreSQL" src="https://img.shields.io/badge/Supabase-Postgres_%2B_RLS-14181b?style=flat-square" />
</p>

<p align="center">
  Paste any public GitHub Pull Request URL, launch a curated sample PR with zero setup, or sign in with GitHub to review private repos and publish batched inline <code>```suggestion</code> reviews directly back to GitHub.
</p>

---

## Live Sample Sandbox (No Sign-In Required)

Every fixture runs live through the **FastAPI → LangGraph → Gemini** pipeline from local diffs — no GitHub token or account needed.

| Sheet | Sample PR | Focus | Stack | Action |
| :---: | --- | --- | --- | --- |
| `01` | **Auth & SQL Injection** | SQL interpolation & forged JWT acceptance | `Python` | [Inspect live →](https://mypr-frontend.onrender.com/review?sample=auth-sql-injection) |
| `02` | **Async Race & Resource Leak** | Concurrency bugs & unclosed handles | `Python` | [Inspect live →](https://mypr-frontend.onrender.com/review?sample=async-race-resource-leak) |
| `03` | **SSRF & Path Traversal** | Outbound URL allowlists & path escape | `Python` | [Inspect live →](https://mypr-frontend.onrender.com/review?sample=ssrf-path-traversal) |
| `04` | **React & TS State Bugs** | Stale closures & effect race conditions | `TSX` | [Inspect live →](https://mypr-frontend.onrender.com/review?sample=react-ts-state-edge-cases) |

---

## What Makes It Different

Most AI code reviewers return a single unanchored wall of text. **myPR** treats every review as a verifiable, line-numbered check-set.

| Problem | How myPR Solves It |
| --- | --- |
| **Hallucinated line numbers** | Parses every unified diff hunk deterministically, validates every LLM line anchor, clamps/drops invalid references, strips no-op patches, and deduplicates overlaps before streaming. |
| **Opaque, blocking waits** | Streams stage updates (`validating → fetching → triaging → analyzing → verifying → summarizing → completed`) and findings live over SSE with 15s keepalive heartbeats, mid-stream cancel, and per-file failure isolation. |
| **Private repo cache leaks** | Scopes TTL/LRU cache keys strictly by tenant (`public:{pr}:{sha}:{prompt}` vs `user:{id}:{pr}:{sha}:{prompt}`), so private PR findings never leak to anonymous or other users. |
| **Broken GitHub API posts** | Publishes one batched review with native ```` ```suggestion ```` blocks, automatically downgrades self-PR `APPROVE` / `REQUEST_CHANGES` to `COMMENT`, and folds findings into the summary body on `422` stale-anchor responses — zero lost feedback. |
| **Auth fragility on static hosts** | Pairs a Render Static Site with a single GitHub App backend (`SameSite=None; Secure`, exact `ALLOWED_ORIGINS`, constant-time `X-CSRF-Token`) while keeping anonymous public/sample mode crash-free when DB/OAuth vars are unset. |

---

## Architecture

```mermaid
flowchart LR
    UI["Next.js 16 Static Site (Render)"] -->|"HTTPS + SSE + Cookies / X-CSRF-Token"| API["FastAPI Backend (Docker / Render)"]
    API --> Guards["Validation · Rate Limit · Scoped LRU Cache"]
    Guards --> Graph["LangGraph Review Pipeline"]
    Graph -->|"httpx AsyncClient (User token / GITHUB_TOKEN)"| GH["GitHub REST API"]
    Graph -->|"Local fixture diffs"| Samples["4 Sample PRs"]
    Graph -->|"langchain-google-genai"| Gemini["Gemini 3.5 Flash-Lite"]
    Graph -.->|"Optional traces"| LS["LangSmith"]
    API <-->|"SQLAlchemy asyncpg + Alembic"| DB["Supabase Postgres (RLS)"]
    API -->|"POST /api/github/reviews/publish"| GHWrite["Batched PR Review + Suggestions"]
```

### Workbench Capabilities

- **3-pane Blueprint Check-Set UI** — sheet index rail, syntax-highlighted unified diff viewer (`shiki`) with dual line numbers, and sign-off risk rail with copyable patches and Markdown/JSON export.
- **Full light & dark parity** — architectural drafting vellum (light default) and deep diazo night table (dark toggle), sharp `1px` rules, zero drop shadows, `tabular-nums` coordinates, and `j` / `k` / `Escape` keyboard navigation.
- **Honest coverage reporting** — skipped lockfiles/generated assets, diff-budget truncation, partial per-file failures, and stale-anchor fallbacks are always surfaced explicitly.

---

## Security & Auth Posture

| Control | Implementation |
| --- | --- |
| **Token storage** | GitHub App OAuth tokens encrypted at rest with **Fernet** (`cryptography`); raw session and OAuth `state` tokens never touch Postgres (stored as **SHA-256** digests). |
| **OAuth & CSRF** | Single-use DB-backed `oauth_states` (10 min TTL, deleted before token exchange), open-redirect guard (`safe_redirect_path`), and constant-time `hmac.compare_digest` `X-CSRF-Token` checks on logout and publish. |
| **Expiring credentials** | Uses expiring GitHub App user tokens with automatic transparent refresh (`deps_auth.py`), and never touches `Contents: write` for publishing (Option B uses GitHub's native *Commit suggestion* UI). |
| **Database lockdown** | Supabase Postgres tables (`users`, `sessions`, `oauth_states`, `installations`, `alembic_version`) run with **Row Level Security enabled** and zero public REST policies. |
| **Outbound safety** | HTTPS host allowlisting (`api.github.com` / `github.com`), `follow_redirects=False`, strict `owner/repo` segment regex validation, per-IP rate limiting, and secret-redacted `structlog` logs. |

---

## Repository Structure

```text
myPR/
├── backend/                  # FastAPI, LangGraph, Gemini, SQLAlchemy async, Alembic, Docker
│   ├── app/api/              # health, samples, reviews (SSE), auth (OAuth), github (repos/publish)
│   ├── app/db/               # SQLAlchemy 2.0 models & Session pooler normalization
│   ├── app/graph/            # LangGraph review state & workflow
│   ├── app/observability/    # Typed error taxonomy, structlog redaction, LangSmith tags
│   ├── app/services/         # Diff parser, anchor verifier, GitHub App/Writer, Fernet crypto, cache
│   ├── alembic/              # Async database migrations (0001_g1_github_auth)
│   ├── data/samples/         # 4 curated local PR diff fixtures
│   └── tests/                # Unit, integration, OAuth/CSRF, cache-isolation, and publish tests
├── frontend/                 # Next.js 16 (App Router), React 19, TypeScript 5.9, Tailwind v4
│   ├── public/icon.svg       # myPR stamp favicon
│   ├── src/app/              # / (Launchpad) and /review (3-pane workbench)
│   ├── src/components/       # DiffViewer, PublishReviewModal, RepoPrDrawer, AuthMenu, AsciiDiffSheets
│   ├── src/hooks/            # useReviewStream (SSE reducer, cancellation, dedupe)
│   ├── src/__tests__/        # Vitest unit & component suites
│   └── e2e/                  # Playwright end-to-end review flow
├── docs/                     # Light/dark adaptive Blueprint Check-Set README banners
├── .github/workflows/        # backend-ci.yml, frontend-ci.yml, keep-alive.yml (10m warm ping)
├── render.yaml               # Render Blueprint (mypr-backend Docker + mypr-frontend Static Site)
└── docker-compose.yml        # Local containerized backend
```

---

## Local Development

### 1. Backend

```bash
cd backend
cp .env.example .env
# Add GEMINI_API_KEY (and optional GITHUB_TOKEN, DATABASE_URL, GITHUB_APP_*)
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

*Containerized alternative:* `docker compose up --build backend`

### 2. Frontend

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

Open `http://localhost:3000`.

### 3. Optional Database Migrations (for GitHub Login)

```bash
cd backend
DATABASE_URL="postgresql://..." uv run alembic upgrade head
```

---

## Verification

| Layer | Commands |
| --- | --- |
| **Backend** (`cd backend`) | `uv run ruff check .` · `uv run ruff format --check .` · `uv run mypy app` · `uv run pytest` |
| **Frontend** (`cd frontend`) | `npm run lint` · `npm run typecheck` · `npm test` · `npm run build` |
| **E2E** (`cd frontend`) | `npx playwright install chromium` *(once)* · `npm run test:e2e` |

---

<details>
<summary><strong>Environment Variables Reference</strong></summary>

### Backend (`backend/.env.example`)

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `GEMINI_API_KEY` | Yes (live reviews) | unset | Google AI Studio / Gemini API key |
| `GEMINI_MODEL` | No | `gemini-3.5-flash-lite` | Gemini model slug |
| `GITHUB_TOKEN` | Recommended | unset | Raises public GitHub REST limit from 60 to 5,000 req/hr |
| `ALLOWED_ORIGINS` | Yes in prod | `["http://localhost:3000","http://127.0.0.1:3000"]` | JSON list or CSV of exact frontend origins (no trailing slash) |
| `ALLOWED_ORIGIN_REGEX` | No | unset | Optional origin regex |
| `APP_ENV` | No | `development` | `development` \| `staging` \| `production` \| `test` |
| `LOG_FORMAT` / `LOG_LEVEL` | No | `console` / `INFO` | Use `json` in production |
| `LANGSMITH_TRACING` / `LANGSMITH_API_KEY` | No | `false` / unset | Optional LangSmith tracing |
| `LANGSMITH_PROJECT` / `EXPOSE_TRACE_URL` | No | `pr-lens` / `false` | Trace project & public link toggle |
| `TRUSTED_PROXY_HOPS` / `RATE_LIMIT_RPM` | No | `0` / `10` | Set `1` behind Render for accurate IP limits |
| `SSE_HEARTBEAT_SECONDS` | No | `15.0` | Keepalive `ping` interval |
| `ENABLE_CACHE` / `CACHE_MAX_ITEMS` / `CACHE_TTL_SECONDS` | No | `true` / `128` / `1800` | Scoped in-memory TTL/LRU cache |
| `MAX_FILES_PER_PR` / `MAX_DIFF_BYTES` / `MAX_LINES_PER_FILE` | No | `20` / `250000` / `1200` | Diff budget guardrails |
| `MAX_LLM_CONCURRENCY` / `REVIEW_TIMEOUT_SECONDS` | No | `4` / `120` | Concurrency & wall-clock caps |
| `KEEP_ALIVE_ENABLED` / `KEEP_ALIVE_INTERVAL_SECONDS` | No | `false` / `600` | Self-ping loop (`true` in `render.yaml`) |
| `DATABASE_URL` | Optional (G1+) | unset | Supabase **Session pooler (`:5432`)** IPv4 Postgres URI |
| `SESSION_SECRET_KEY` | Optional (G1+) | unset | Fernet key (or secret) for token encryption at rest |
| `SESSION_COOKIE_SAMESITE` / `SESSION_COOKIE_SECURE` | No | `lax` / `false` | Use `none` / `true` across separate `*.onrender.com` origins |
| `FRONTEND_BASE_URL` | Optional (G1+) | `http://localhost:3000` | Post-login redirect origin |
| `GITHUB_APP_ID`, `GITHUB_APP_SLUG` | Optional (G1+) | unset | GitHub App identifiers |
| `GITHUB_APP_CLIENT_ID`, `GITHUB_APP_CLIENT_SECRET` | Optional (G1+) | unset | GitHub App OAuth credentials |
| `GITHUB_APP_PRIVATE_KEY` | Optional (G1+) | unset | RSA `.pem` key (`\n`-escaped single line supported) |
| `GITHUB_OAUTH_REDIRECT_URI` | Optional (G1+) | auto | Explicit OAuth callback URL (`https://<backend>/api/auth/github/callback`) |

### Frontend (`frontend/.env.example`)

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | Yes in prod | `http://localhost:8000` | Deployed `mypr-backend` base URL (no trailing slash) |

</details>

<details>
<summary><strong>Deployment Notes (Render Blueprint + Supabase)</strong></summary>

1. **`mypr-backend`** — Docker Web Service (`backend/Dockerfile`), health check at `/api/health`, internal 10-min self-ping keep-alive (`KEEP_ALIVE_ENABLED=true`).
2. **`mypr-frontend`** — Static Site built with `STATIC_EXPORT=true npm run build`, rewrite `/review` → `/review.html`.
3. **Supabase Postgres (optional, enables GitHub Login)** — Use the **Session pooler (`:5432`)** IPv4 URI (not Direct IPv6 or Transaction `:6543`), do not append `?sslmode=require` (`asyncpg`), run `uv run alembic upgrade head`, and enable RLS on all `public` tables with no public policies.
4. **Live smoke test note** — Render free instances sleep when idle; the status badge transitions cleanly from `Waking sandbox…` to `Engine ready` once awake.

</details>

---

<p align="center">
  <sub>Built by <a href="https://github.com/Atulya-Juyal">Atulya Juyal</a> · Deployed on Render &amp; Supabase</sub>
</p>
