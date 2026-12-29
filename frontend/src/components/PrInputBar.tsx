"use client";

import { Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";
import { parseGitHubPrUrl } from "@/lib/validation";

interface PrInputBarProps {
  initialUrl?: string;
  compact?: boolean;
}

export function PrInputBar({ initialUrl = "", compact = false }: PrInputBarProps) {
  const router = useRouter();
  const [url, setUrl] = useState(initialUrl);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const result = parseGitHubPrUrl(url);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    setError(null);
    setSubmitting(true);
    router.push(`/review?url=${encodeURIComponent(result.value.canonical_url)}`);
  };

  return (
    <form onSubmit={handleSubmit} noValidate className="w-full">
      <div className="flex flex-col items-stretch gap-2.5 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <input
            type="url"
            name="prUrl"
            value={url}
            onChange={(e) => {
              setUrl(e.target.value);
              if (error) setError(null);
            }}
            placeholder="https://github.com/owner/repo/pull/184"
            aria-label="GitHub Pull Request URL"
            aria-invalid={error ? "true" : "false"}
            aria-describedby={error ? "pr-url-error" : undefined}
            autoComplete="off"
            spellCheck={false}
            className={`w-full rounded-[1px] border bg-surface-raised px-3.5 font-mono text-[13px] text-ink transition-colors placeholder:text-ink-subtle focus:border-blueline focus:outline-none ${
              error ? "border-sev-critical" : "border-border-strong"
            } ${compact ? "py-2 text-xs" : "py-3"}`}
          />
        </div>
        <button
          type="submit"
          disabled={submitting}
          className={`inline-flex shrink-0 cursor-pointer items-center justify-center gap-2 rounded-[1px] border border-accent bg-accent px-6 font-sans text-[13px] font-semibold tracking-wide text-on-primary transition-colors hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-65 ${
            compact ? "px-4 py-2 text-xs" : "py-3"
          }`}
        >
          {submitting ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              Opening…
            </>
          ) : (
            <span>Run Review</span>
          )}
        </button>
      </div>
      {error && (
        <p id="pr-url-error" role="alert" className="mt-2 text-xs font-medium text-sev-critical">
          {error}
        </p>
      )}
    </form>
  );
}
