import { afterEach, describe, expect, it, vi } from "vitest";
import { extractSseFrames, streamReview } from "@/lib/sse";
import type { ErrorDetail, SSEEvent } from "@/lib/types";

function makeStreamFromChunks(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
      }
      controller.close();
    },
  });
}

describe("SSE parser and streamReview client", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("extracts frames across partial chunks, comments, and tolerates malformed JSON", () => {
    const raw =
      ':keepalive\n\nevent: ping\ndata: {"event_id":"1","run_id":"r","timestamp":"t","type":"ping","payload":{"ts":10}}\n\n' +
      'data: {not-valid-json}\n\n' +
      'data: {"event_id":"2","run_id":"r","timestamp":"t","type":"stage.changed",\n' +
      'data: "payload":{"stage":"triaging","label":"Triaging","progress_pct":30}}\n\n' +
      "data: partial";

    const { events, remainder } = extractSseFrames(raw);
    expect(events).toHaveLength(2);
    expect(events[0]?.type).toBe("ping");
    expect(events[1]?.type).toBe("stage.changed");
    expect(remainder).toBe("data: partial");
  });

  it("handles chunk-split UTF-8 stream and terminates cleanly on run.completed", async () => {
    const full =
      'id: 1\r\nevent: run.started\r\ndata: {"event_id":"1","run_id":"r1","timestamp":"t","type":"run.started","payload":{"pr_ref":"a/b#1","is_sample":true,"cache_hit":false,"prompt_version":"v1","trace_url":null}}\r\n\r\n' +
      'id: 2\r\nevent: run.completed\r\ndata: {"event_id":"2","run_id":"r1","timestamp":"t","type":"run.completed","payload":{"duration_ms":12,"files_reviewed":1,"files_skipped":0,"findings_count":0,"dropped_invalid_anchors":0,"partial_failures":0,"token_usage":{"input_tokens":1,"output_tokens":2,"total_tokens":3},"cache_hit":false}}\r\n\r\n';
    const mid = Math.floor(full.length / 2);

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        body: makeStreamFromChunks([full.slice(0, mid), full.slice(mid)]),
      }),
    );

    const received: SSEEvent[] = [];
    const onUnexpectedClose = vi.fn();
    await streamReview({ sample_id: "auth-sql-injection" }, new AbortController().signal, {
      onEvent: (ev) => received.push(ev),
      onPreStreamError: vi.fn(),
      onUnexpectedClose,
    });

    expect(received.map((e) => e.type)).toEqual(["run.started", "run.completed"]);
    expect(onUnexpectedClose).not.toHaveBeenCalled();
  });

  it("reports pre-stream 429 with Retry-After and unexpected mid-stream EOF", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 429,
        headers: new Headers({ "retry-after": "25" }),
        json: async () => ({
          error: {
            code: "APP_RATE_LIMITED",
            message: "Too many requests",
            retryable: true,
          },
        }),
      }),
    );

    let capturedError: ErrorDetail | null = null;
    await streamReview({ sample_id: "auth-sql-injection" }, new AbortController().signal, {
      onEvent: vi.fn(),
      onPreStreamError: (err) => {
        capturedError = err;
      },
      onUnexpectedClose: vi.fn(),
    });

    expect(capturedError).toMatchObject({
      code: "APP_RATE_LIMITED",
      retry_after_seconds: 25,
    });

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        body: makeStreamFromChunks([
          'data: {"event_id":"1","run_id":"r1","timestamp":"t","type":"ping","payload":{"ts":1}}\n\n',
        ]),
      }),
    );

    const onUnexpectedClose = vi.fn();
    await streamReview({ sample_id: "auth-sql-injection" }, new AbortController().signal, {
      onEvent: vi.fn(),
      onPreStreamError: vi.fn(),
      onUnexpectedClose,
    });
    expect(onUnexpectedClose).toHaveBeenCalledTimes(1);
  });
});
