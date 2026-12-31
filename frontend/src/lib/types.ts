/**
 * TypeScript contract types mirroring backend Pydantic v2 schemas (`backend/app/schemas/`).
 */

export type ErrorCode =
  | "INVALID_PR_URL"
  | "INVALID_REQUEST"
  | "APP_RATE_LIMITED"
  | "PR_NOT_FOUND"
  | "PR_ACCESS_DENIED"
  | "GITHUB_RATE_LIMITED"
  | "GITHUB_UPSTREAM_ERROR"
  | "PR_EMPTY_DIFF"
  | "PR_TOO_LARGE"
  | "PARTIAL_FILE_FAILURE"
  | "LLM_QUOTA_EXCEEDED"
  | "LLM_TIMEOUT"
  | "REVIEW_TIMEOUT"
  | "LLM_OUTPUT_INVALID"
  | "CLIENT_DISCONNECTED"
  | "AUTH_REQUIRED"
  | "AUTH_INVALID_STATE"
  | "AUTH_NOT_CONFIGURED"
  | "CSRF_INVALID"
  | "GITHUB_AUTH_FAILED"
  | "GITHUB_PUBLISH_FAILED"
  | "INTERNAL_ERROR";

export interface ErrorDetail {
  code: ErrorCode;
  message: string;
  retryable: boolean;
  retry_after_seconds?: number | null;
  request_id?: string | null;
}

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
  environment: string;
}

export interface ReadinessChecks {
  gemini_configured: boolean;
  github_token_configured: boolean;
  langsmith_configured: boolean;
  cache_enabled: boolean;
}

export interface ReadinessResponse {
  status: "ready" | "degraded";
  service: string;
  version: string;
  environment: string;
  prompt_version: string;
  checks: ReadinessChecks;
}

export interface SampleSummary {
  id: string;
  title: string;
  subtitle: string;
  repo: string;
  number: number;
  languages: string[];
  tags: string[];
  changed_files: number;
  additions: number;
  deletions: number;
  estimated_seconds: number;
}

export interface SampleListResponse {
  samples: SampleSummary[];
}

export interface ParsedPrUrl {
  owner: string;
  repo: string;
  pull_number: number;
  pr_ref: string;
  canonical_url: string;
}

export interface ReviewRequest {
  pr_url?: string;
  sample_id?: string;
  skip_cache?: boolean;
}

export type DiffLineKind = "context" | "addition" | "deletion";
export type FileChangeStatus = "added" | "modified" | "removed" | "renamed" | "copied" | "changed";

export interface DiffLine {
  kind: DiffLineKind;
  content: string;
  old_line: number | null;
  new_line: number | null;
  no_newline_at_eof: boolean;
}

export interface DiffHunk {
  header: string;
  old_start: number;
  old_count: number;
  new_start: number;
  new_count: number;
  lines: DiffLine[];
}

export interface ParsedFile {
  path: string;
  previous_path: string | null;
  status: FileChangeStatus;
  language: string | null;
  additions: number;
  deletions: number;
  risk_score: number;
  hunks: DiffHunk[];
}

export interface SkippedFile {
  path: string;
  status: FileChangeStatus;
  reason: string;
  additions: number;
  deletions: number;
}

export type Severity = "critical" | "high" | "medium" | "low" | "nit";
export type Category =
  | "security"
  | "bug"
  | "performance"
  | "logic"
  | "edge-case"
  | "maintainability";
export type ReviewSide = "RIGHT" | "LEFT";
export type ReviewVerdict = "APPROVE" | "COMMENT" | "REQUEST_CHANGES";
export type FileAnalysisStatus = "queued" | "analyzing" | "done" | "skipped" | "failed";
export type PipelineStage =
  | "validating"
  | "fetching"
  | "triaging"
  | "analyzing"
  | "verifying"
  | "summarizing"
  | "completed";

export interface PRMetadata {
  pr_ref: string;
  url: string | null;
  title: string;
  description: string;
  author: string;
  repo: string;
  number: number;
  base_ref: string;
  head_ref: string;
  head_sha: string;
  additions: number;
  deletions: number;
  changed_files: number;
  is_sample: boolean;
  sample_id: string | null;
}

export interface Finding {
  id: string;
  file_path: string;
  hunk_header: string;
  line_start: number | null;
  line_end: number | null;
  side: ReviewSide;
  severity: Severity;
  category: Category;
  title: string;
  explanation: string;
  evidence_snippet: string;
  suggested_patch: string | null;
  confidence: number;
  is_file_level: boolean;
}

export interface PRSummary {
  verdict: ReviewVerdict;
  risk_score: number;
  executive_summary: string;
  top_blockers: string[];
  recommended_next_steps: string[];
  severity_counts: Partial<Record<Severity, number>>;
  category_counts: Partial<Record<Category, number>>;
}

export interface TokenUsage {
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
}

interface BaseSSEEvent<T extends string, P> {
  event_id: string;
  run_id: string;
  timestamp: string;
  type: T;
  payload: P;
}

export type RunStartedEvent = BaseSSEEvent<
  "run.started",
  {
    pr_ref: string;
    is_sample: boolean;
    cache_hit: boolean;
    prompt_version: string;
    trace_url: string | null;
  }
>;

export type StageChangedEvent = BaseSSEEvent<
  "stage.changed",
  { stage: PipelineStage; label: string; progress_pct: number }
>;

export type PrMetadataEvent = BaseSSEEvent<"pr.metadata", PRMetadata>;

export type DiffParsedEvent = BaseSSEEvent<
  "diff.parsed",
  {
    files: ParsedFile[];
    skipped_files: SkippedFile[];
    truncated: boolean;
    truncation_reason: string | null;
  }
>;

export type FileStatusEvent = BaseSSEEvent<
  "file.status",
  {
    file_path: string;
    status: FileAnalysisStatus;
    findings_count: number;
    duration_ms: number | null;
    error_code: ErrorCode | null;
    error_message: string | null;
  }
>;

export type FindingCreatedEvent = BaseSSEEvent<"finding.created", Finding>;

export type FindingAdjustedEvent = BaseSSEEvent<
  "finding.adjusted",
  {
    file_path: string;
    action: "clamped_to_file" | "dropped" | "deduplicated";
    reason: string;
  }
>;

export type SummaryCreatedEvent = BaseSSEEvent<"summary.created", PRSummary>;

export type RunCompletedEvent = BaseSSEEvent<
  "run.completed",
  {
    duration_ms: number;
    files_reviewed: number;
    files_skipped: number;
    findings_count: number;
    dropped_invalid_anchors: number;
    partial_failures: number;
    token_usage: TokenUsage;
    cache_hit: boolean;
  }
>;

export type RunErrorEvent = BaseSSEEvent<
  "run.error",
  {
    code: ErrorCode;
    message: string;
    retryable: boolean;
    retry_after_seconds: number | null;
  }
>;

export type PingEvent = BaseSSEEvent<"ping", { ts: number }>;

export type SSEEvent =
  | RunStartedEvent
  | StageChangedEvent
  | PrMetadataEvent
  | DiffParsedEvent
  | FileStatusEvent
  | FindingCreatedEvent
  | FindingAdjustedEvent
  | SummaryCreatedEvent
  | RunCompletedEvent
  | RunErrorEvent
  | PingEvent;

// Milestone G1: GitHub App Authentication & Repo/PR Discovery
export interface AuthUser {
  id: number;
  github_user_id: number;
  login: string;
  name: string | null;
  avatar_url: string | null;
}

export interface AuthStatusResponse {
  enabled: boolean;
  authenticated: boolean;
  user: AuthUser | null;
  csrf_token: string | null;
  app_install_url: string | null;
}

export interface GitHubRepoItem {
  id: number;
  full_name: string;
  owner: string;
  name: string;
  private: boolean;
  description: string | null;
  default_branch: string;
  html_url: string;
  updated_at: string | null;
  open_issues_count: number;
}

export interface GitHubRepoListResponse {
  repos: GitHubRepoItem[];
  installations_connected: number;
  app_install_url: string | null;
}

export interface GitHubPullItem {
  number: number;
  title: string;
  state: string;
  draft: boolean;
  author: string;
  author_avatar_url: string | null;
  repo: string;
  base_ref: string;
  head_ref: string;
  head_sha: string;
  html_url: string;
  updated_at: string | null;
}

export interface GitHubPullListResponse {
  repo: string;
  pulls: GitHubPullItem[];
}

// Milestone G2 (Option B): Publish batched reviews with GitHub suggestion blocks
export interface PublishFindingInput {
  id: string;
  file_path: string;
  line_start: number | null;
  line_end: number | null;
  side: ReviewSide;
  severity: Severity;
  category: Category;
  title: string;
  explanation: string;
  suggested_patch: string | null;
  is_file_level: boolean;
}

export interface PublishReviewRequest {
  repo: string;
  pull_number: number;
  commit_id?: string | null;
  event: ReviewVerdict;
  summary: string;
  risk_score?: number | null;
  findings: PublishFindingInput[];
}

export interface PublishReviewResponse {
  review_id: number;
  html_url: string;
  repo: string;
  pull_number: number;
  event_posted: ReviewVerdict;
  verdict_downgraded: boolean;
  inline_comments_posted: number;
  fallback_comments_count: number;
  commit_id: string;
  message: string;
}
