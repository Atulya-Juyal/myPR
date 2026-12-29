"use client";

import { useEffect, useState } from "react";
import { fetchHealth } from "@/lib/api";

type BadgeState = "connecting" | "waking" | "ready" | "offline";

const STATUS_META: Record<BadgeState, { label: string; squareClass: string; textClass: string }> = {
  connecting: {
    label: "Checking engine…",
    squareClass: "bg-ink-subtle animate-pulse",
    textClass: "text-ink-muted",
  },
  waking: {
    label: "Waking sandbox…",
    squareClass: "bg-sev-high animate-pulse",
    textClass: "text-sev-high",
  },
  ready: {
    label: "Engine ready",
    squareClass: "bg-patch-add",
    textClass: "text-ink",
  },
  offline: {
    label: "Backend offline",
    squareClass: "bg-sev-critical",
    textClass: "text-sev-critical",
  },
};

export function BackendStatusBadge() {
  const [state, setState] = useState<BadgeState>("connecting");

  useEffect(() => {
    const controller = new AbortController();
    const wakeTimer = window.setTimeout(() => {
      setState((current) => (current === "connecting" ? "waking" : current));
    }, 2_000);

    fetchHealth(controller.signal)
      .then(() => {
        window.clearTimeout(wakeTimer);
        if (!controller.signal.aborted) {
          setState("ready");
        }
      })
      .catch((error: unknown) => {
        window.clearTimeout(wakeTimer);
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        if (!controller.signal.aborted) {
          setState("offline");
        }
      });

    return () => {
      window.clearTimeout(wakeTimer);
      controller.abort();
    };
  }, []);

  const meta = STATUS_META[state];

  return (
    <div
      role="status"
      aria-live="polite"
      className="inline-flex shrink-0 items-center gap-2 whitespace-nowrap px-3 py-1.5 text-[12px] font-medium"
    >
      <span className={meta.textClass}>{meta.label}</span>
      <span className={`h-2.5 w-2.5 shrink-0 ${meta.squareClass}`} aria-hidden="true" />
    </div>
  );
}
