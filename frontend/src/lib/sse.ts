import { getApiBaseUrl } from "@/lib/api";
import type { ErrorCode, ErrorDetail, ReviewRequest, SSEEvent } from "@/lib/types";

export interface StreamReviewCallbacks {
  onEvent: (event: SSEEvent) => void;
  onPreStreamError: (error: ErrorDetail) => void;
  onUnexpectedClose: () => void;
}

function parseRetryAfterHeader(value: string | null): number | null {
  if (!value) return null;
  const numeric = Number(value);
  if (Number.isFinite(numeric) && numeric > 0) {
    return Math.ceil(numeric);
  }
  return null;
}

function fallbackErrorCodeForStatus(status: number): ErrorCode {
  if (status === 429) return "APP_RATE_LIMITED";
  if (status === 404) return "PR_NOT_FOUND";
  if (status === 422 || status === 400) return "INVALID_REQUEST";
  return "INTERNAL_ERROR";
}

function isErrorDetail(value: unknown): value is ErrorDetail {
  if (!value || typeof value !== "object") return false;
  const rec = value as Record<string, unknown>;
  return typeof rec.code === "string" && typeof rec.message === "string";
}

/**
 * Parse complete SSE event blocks from a normalized (`\n`) buffer.
 * Returns parsed events plus the incomplete trailing remainder to carry over.
 */
export function extractSseFrames(buffer: string): { events: SSEEvent[]; remainder: string } {
  const events: SSEEvent[] = [];
  const blocks = buffer.split("\n\n");
  const remainder = blocks.pop() ?? "";

  for (const block of blocks) {
    if (!block.trim()) continue;
    const dataLines: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith(":")) continue; // SSE comment
      if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trimStart());
      }
    }
    if (dataLines.length === 0) continue;
    const payloadText = dataLines.join("\n");
    try {
      const parsed = JSON.parse(payloadText) as SSEEvent;
      if (parsed && typeof parsed === "object" && typeof parsed.type === "string") {
        events.push(parsed);
      }
    } catch {
      // Tolerate malformed JSON frame without aborting the live stream.
    }
  }

  return { events, remainder };
}

/**
 * Stream a review over `POST /api/reviews/stream` using `fetch` + `ReadableStream`.
 * Supports `AbortController` cancellation, chunk boundary reassembly, and pre-stream errors.
 */
export async function streamReview(
  requestBody: ReviewRequest,
  signal: AbortSignal,
  callbacks: StreamReviewCallbacks,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}/api/reviews/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      credentials: "include",
      body: JSON.stringify(requestBody),
      cache: "no-store",
      signal,
    });
  } catch (error: unknown) {
    if (error instanceof DOMException && error.name === "AbortError") {
      return;
    }
    callbacks.onPreStreamError({
      code: "INTERNAL_ERROR",
      message: "Could not reach the myPR backend. Make sure it is running and try again.",
      retryable: true,
    });
    return;
  }

  if (!response.ok) {
    const retryAfter = parseRetryAfterHeader(response.headers.get("retry-after"));
    let errorDetail: ErrorDetail | null = null;
    try {
      const body = (await response.json()) as { error?: unknown };
      if (isErrorDetail(body.error)) {
        errorDetail = {
          ...body.error,
          retry_after_seconds: body.error.retry_after_seconds ?? retryAfter,
        };
      }
    } catch {
      // Non-JSON error body; fall through to safe generic detail.
    }

    callbacks.onPreStreamError(
      errorDetail ?? {
        code: fallbackErrorCodeForStatus(response.status),
        message: `Review request failed with HTTP ${response.status}.`,
        retryable: response.status >= 500 || response.status === 429,
        retry_after_seconds: retryAfter,
      },
    );
    return;
  }

  const reader = response.body?.getReader();
  if (!reader) {
    callbacks.onUnexpectedClose();
    return;
  }

  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let sawTerminalEvent = false;

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n").replace(/\r/g, "\n");
      const { events, remainder } = extractSseFrames(buffer);
      buffer = remainder;

      for (const ev of events) {
        if (ev.type === "run.completed" || ev.type === "run.error") {
          sawTerminalEvent = true;
        }
        callbacks.onEvent(ev);
      }
    }

    buffer += decoder.decode().replace(/\r\n/g, "\n").replace(/\r/g, "\n");
    if (buffer.trim()) {
      const { events } = extractSseFrames(`${buffer}\n\n`);
      for (const ev of events) {
        if (ev.type === "run.completed" || ev.type === "run.error") {
          sawTerminalEvent = true;
        }
        callbacks.onEvent(ev);
      }
    }
  } catch (error: unknown) {
    if (error instanceof DOMException && error.name === "AbortError") {
      return;
    }
    if (!sawTerminalEvent) {
      callbacks.onUnexpectedClose();
    }
    return;
  } finally {
    reader.releaseLock();
  }

  if (!sawTerminalEvent && !signal.aborted) {
    callbacks.onUnexpectedClose();
  }
}
