---
version: 1
slug: "frontend-src-app-page-tsx"
primary_target: "frontend/src/app/page.tsx"
related_targets: ["frontend/src/app/review/page.tsx"]
---

# PR-Lens Launchpad & Review Workbench

- **Scope:** `frontend/src/app/page.tsx`, `frontend/src/app/review/page.tsx`, and shared UI components in `frontend/src/components/`
- **Mode:** Launchpad (`/`) = `persuade`; Review Workbench (`/review`) = `operate`
- **Audience:** Developers pasting public GitHub PR URLs and hiring managers/reviewers evaluating AI engineering craft via curated sample PRs
- **Job:** Understand PR-Lens's hunk-verified streaming mechanism in seconds, launch a live review with zero friction, inspect grounded line-level findings, filter, jump by keyboard, and copy patches or export reports
- **Proof:** Real hunk-verified sample diff excerpt (`app/auth/login.py` line 12 SQLi -> line 13 parameterized fix), four live sample PRs from `GET /api/samples`, deterministic line anchors, transparent skipped-file disclosures
- **Constraints:** Keep Next.js 16 + React 19 + Tailwind CSS v4 + `lucide-react` + `shiki/bundle/web`; preserve all API/SSE hooks and test suites; support both light and dark themes; strictly read-only sandbox

## Direction contract

- **THESIS:** PR-Lens presents code review as an architectural redline check-set — every AI finding is a falsifiable line-numbered correction tied to a drafting sheet, refusing the near-black neon AI-tool template and Stitch optical-grid reticle.
- **OWN-WORLD:** Cool drafting vellum (`#eef0ee` / `#f7f8f6` light) and deep diazo night slate (`#111519` / `#171c22` dark), graphite rule lines with corner registration ticks, carmine redline stamps (`#b91c22` / `#e86368`) for defects and primary actions, muted emerald seals (`#0f6e4b` / `#4bc292`) for patches and approvals, `Barlow Condensed` display headings, `Public Sans` body copy, and `JetBrains Mono` strictly on code, coordinates, and URLs.
- **STORY:** Visitors see how line-level verification works immediately via the annotated `login.py` excerpt, paste any public GitHub PR URL or click one of four indexed check-sheet samples, watch live stage-by-stage SSE streaming, and copy verified patches or Markdown reports.
- **FIRST VIEWPORT:** Ruled title-block header bar (`PR-Lens`, `v0.1.0`, theme switch, `Engine ready`); split drafting hero with monumental headline left and PR URL input + carmine `Run Review` stamp right; ruled 4-column indexed check-sheet row for the four sample PRs; top of the annotated `login.py` redline diff preview peeking below.
- **FORM:** Blueprint Check-Set (candidate 1 / `IMPECCABLE’S PICK`), `seed:68aff768751fad22` (approved decision comp: `.impeccable/mocks/decision/model-pick.jpg`).
- **FINISH:** "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance"
