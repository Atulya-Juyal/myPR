# PR-Lens

Autonomous PR & Code Review Sandbox powered by **FastAPI (SSE)**, **LangGraph**, **Gemini 3.5 Flash-Lite**, **LangSmith**, and **Next.js (App Router)**.

Paste any public GitHub Pull Request URL — or select one of four curated sample PRs — to watch a live, streaming, line-by-line AI code review with security/bug flags, deterministic hunk-anchor verification, copyable suggested patches, GitHub ```` ```suggestion ```` blocks, and client-side Markdown/JSON export.

---

## Architecture

```mermaid
flowchart LR
    UI["Next.js Dark UI (Vercel)"] -->|"GET /api/health, /api/samples"| API["FastAPI Backend (Docker / Render)"]
    UI -->|"POST /api/reviews/stream (fetch SSE)"| API
    API --> Guards["Validation, Rate Limiter, TTL/LRU Cache"]
    Guards --> Graph["LangGraph Review Workflow"]
    Graph -->|"httpx AsyncClient (optional GITHUB_TOKEN)"| GH["GitHub REST API"]
    Graph -->|"Local diff fixtures"| Samples["4 Curated Sample PRs"]
    Graph -->|"langchain-google-genai"| Gemini["Gemini 3.5 Flash-Lite"]
    Graph -->|"Async traces, tags, tokens"| LS["LangSmith"]
    Graph -->|"Updates + custom events"| API
    API -->|"SSE + 15s keepalive pings"| UI
```

### Repository Structure

- `backend/` — Python 3.12+ (`uv`), FastAPI, Pydantic v2, `structlog`, LangGraph, `langchain-google-genai`, LangSmith, `httpx`, multi-stage `Dockerfile`
- `frontend/` — Next.js 16 (App Router), React 19, TypeScript 5.9, Tailwind CSS v4, `shiki/bundle/web`, `lucide-react`, Vitest, Playwright
- `.github/workflows/` — `backend-ci.yml` (`ruff`, `mypy`, `pytest`) and `frontend-ci.yml` (`eslint`, `tsc`, `vitest`, `next build`, Playwright)
- `render.yaml` — Render Docker blueprint for the backend service
- `docker-compose.yml` — Local containerized backend runner

---

## Environment Variables

### Backend (`backend/.env.example`)

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `GEMINI_API_KEY` | Yes (for live reviews) | unset | Google AI Studio / Gemini API key |
| `GEMINI_MODEL` | No | `gemini-3.5-flash-lite` | Gemini model slug (e.g. `gemini-3.5-flash-lite` or `gemini-3.8-flash`) |
| `GITHUB_TOKEN` | Recommended in prod | unset | Raises GitHub REST limit from 60 to 5,000 req/hr |
| `ALLOWED_ORIGINS` | Yes in prod | `["http://localhost:3000","http://127.0.0.1:3000"]` | JSON list or comma-separated allowed frontend origins |
| `ALLOWED_ORIGIN_REGEX` | No | unset | Optional regex (e.g. Vercel preview URLs) |
| `APP_ENV` | No | `development` | `development` \| `staging` \| `production` \| `test` |
| `LOG_FORMAT` | No | `console` | `console` locally, `json` in production |
| `LOG_LEVEL` | No | `INFO` | `DEBUG` \| `INFO` \| `WARNING` \| `ERROR` |
| `LANGSMITH_TRACING` | No | `false` | Set `true` with `LANGSMITH_API_KEY` to trace runs |
| `LANGSMITH_API_KEY` | No | unset | LangSmith API key |
| `LANGSMITH_PROJECT` | No | `pr-lens` | LangSmith project name |
| `LANGSMITH_ENDPOINT` | No | `https://api.smith.langchain.com` | Use EU endpoint if your workspace is EU-hosted |
| `EXPOSE_TRACE_URL` | No | `false` | Show trace links in UI (`false` recommended for public prod) |
| `TRUSTED_PROXY_HOPS` | No | `0` | Set `1` behind Render's reverse proxy for accurate IP rate limiting |
| `RATE_LIMIT_RPM` | No | `10` | Per-IP review requests per minute |
| `SSE_HEARTBEAT_SECONDS` | No | `15.0` | Keepalive `ping` interval to prevent proxy idle drops |
| `ENABLE_CACHE` | No | `true` | In-memory TTL/LRU cache keyed by `{pr_ref}:{head_sha}:{prompt_version}` |
| `CACHE_MAX_ITEMS` | No | `128` | Max cached review entries |
| `CACHE_TTL_SECONDS` | No | `1800` | Cache TTL in seconds |
| `MAX_FILES_PER_PR` | No | `20` | Highest-risk files reviewed per PR |
| `MAX_DIFF_BYTES` | No | `250000` | Total UTF-8 diff budget per PR |
| `MAX_LINES_PER_FILE` | No | `1200` | Per-file patch line limit |
| `MAX_LLM_CONCURRENCY` | No | `4` | Max concurrent Gemini file reviews |
| `REVIEW_TIMEOUT_SECONDS` | No | `120` | Hard wall-clock deadline per review stream |
| `PROMPT_VERSION` | No | `v1` | Included in cache keys and LangSmith tags |

### Frontend (`frontend/.env.example`)

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | Yes in prod | `http://localhost:8000` | Deployed Render backend base URL (no trailing slash) |

---

## Local Development

### Backend

```bash
cd backend
cp .env.example .env
# Add GEMINI_API_KEY (and optional GITHUB_TOKEN / LANGSMITH_API_KEY) to .env
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

Or run the containerized backend with Docker Compose:

```bash
docker compose up --build backend
```

### Frontend

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

Open http://localhost:3000.

---

## Verification & Quality Checks

### Backend

```bash
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy app
uv run pytest
```

Live Gemini + LangSmith sample evaluation (requires `GEMINI_API_KEY`):

```bash
cd backend
uv run python tests/evals/run_sample_eval.py
```

Checks seeded-bug recall (≥75%) and exact diff line-anchor validity (≥95%) across all 4 curated sample PRs.

### Frontend

```bash
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
npx playwright install chromium   # one-time
npm run test:e2e
```

---

## Cloud Deployment Checklist

### 1. Backend on Render (using `render.yaml`)

1. Push this repo to GitHub and create a new **Blueprint** on Render pointing at `render.yaml`.
2. Fill in the `sync: false` secrets in the Render dashboard:
   - `GEMINI_API_KEY`
   - `GITHUB_TOKEN` *(fine-grained read-only public token strongly recommended so visitors don't exhaust GitHub's shared 60 req/hr IP limit)*
   - `ALLOWED_ORIGINS` (e.g. `["https://pr-lens.vercel.app"]`)
   - Optional `ALLOWED_ORIGIN_REGEX` (e.g. `^https://pr-lens-.*\.vercel\.app$`)
   - Optional `LANGSMITH_TRACING=true` + `LANGSMITH_API_KEY`
3. Confirm `https://<your-render-service>.onrender.com/api/health` returns `{"status":"ok",...}` and `/api/health/ready` shows `"status":"ready"`.

### 2. Frontend on Vercel

1. Import the GitHub repo into Vercel and set **Root Directory** to `frontend`.
2. Add environment variable `NEXT_PUBLIC_API_BASE_URL=https://<your-render-service>.onrender.com`.
3. Deploy and update Render's `ALLOWED_ORIGINS` if the assigned Vercel domain differs.

### 3. Live Post-Deploy Demo Checklist

1. Landing page status badge transitions cleanly from `Waking sandbox…` (if Render was asleep) to `Engine ready`.
2. All 4 curated sample PRs stream findings live with valid inline diff anchors and copyable patches.
3. A small public GitHub PR streams line-by-line review comments accurately.
4. A large public PR caps gracefully and lists skipped files with reasons in the drawer.
5. A private or nonexistent PR URL shows an actionable `PR_NOT_FOUND` banner with a Sample PR link.
6. Clicking **Cancel** mid-stream stops work cleanly while preserving already-streamed findings.
7. LangSmith captures nested graph + Gemini spans with tags, token usage, and zero leaked secrets.
8. Dark-mode readability and horizontal diff scrolling look clean on desktop and narrow viewports.
