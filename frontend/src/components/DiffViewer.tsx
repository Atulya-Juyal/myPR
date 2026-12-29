"use client";

import { AlertTriangle, CheckCircle2, Loader2 } from "lucide-react";
import { Fragment, useEffect, useMemo, useState } from "react";
import { FindingCard } from "@/components/FindingCard";
import { useTheme } from "@/components/ThemeProvider";
import type { FileStatusInfo } from "@/hooks/useReviewStream";
import { groupFindingsForFile, lineAnchorKey } from "@/lib/diff-utils";
import type { Finding, ParsedFile } from "@/lib/types";

interface TokenSpan {
  content: string;
  color?: string;
}

const MAX_HIGHLIGHT_LINES = 500;
const highlightCache = new Map<string, TokenSpan[][]>();

async function highlightFileLines(
  cacheKey: string,
  lang: string,
  themeName: "github-dark-default" | "github-light-default",
  rawLines: string[],
): Promise<TokenSpan[][] | null> {
  const existing = highlightCache.get(cacheKey);
  if (existing) return existing;

  try {
    const shiki = await import("shiki/bundle/web");
    const result = await shiki.codeToTokens(rawLines.join("\n"), {
      lang: lang as Parameters<typeof shiki.codeToTokens>[1]["lang"],
      theme: themeName,
    });
    const tokenized = result.tokens.map((row) =>
      row.map((tok) => ({ content: tok.content, color: tok.color })),
    );
    highlightCache.set(cacheKey, tokenized);
    return tokenized;
  } catch {
    return null;
  }
}

function extractOriginalLines(file: ParsedFile, finding: Finding): string[] {
  if (finding.is_file_level || finding.line_start === null || finding.line_end === null) {
    return [];
  }
  const start = Math.min(finding.line_start, finding.line_end);
  const end = Math.max(finding.line_start, finding.line_end);
  const lines: string[] = [];
  for (const hunk of file.hunks) {
    for (const ln of hunk.lines) {
      const lineNo = finding.side === "LEFT" ? ln.old_line : ln.new_line;
      const matchesSide =
        finding.side === "LEFT"
          ? ln.kind === "deletion" || ln.kind === "context"
          : ln.kind === "addition" || ln.kind === "context";
      if (matchesSide && lineNo !== null && lineNo >= start && lineNo <= end) {
        lines.push(ln.content);
      }
    }
  }
  return lines;
}

interface DiffViewerProps {
  file: ParsedFile;
  statusInfo?: FileStatusInfo;
  findings: Finding[];
  focusedFindingId: string | null;
  onFocusFinding: (id: string) => void;
}

export function DiffViewer({
  file,
  statusInfo,
  findings,
  focusedFindingId,
  onFocusFinding,
}: DiffViewerProps) {
  const { theme } = useTheme();
  const shikiTheme = theme === "dark" ? "github-dark-default" : "github-light-default";

  const flatCodeLines = useMemo(
    () => file.hunks.flatMap((hunk) => hunk.lines.map((ln) => ln.content)),
    [file.hunks],
  );
  const cacheKey = `${file.path}:${file.language ?? "plain"}:${shikiTheme}:${flatCodeLines.length}`;
  const [highlightEntry, setHighlightEntry] = useState<{
    key: string;
    tokens: TokenSpan[][];
  } | null>(() => {
    const cached = highlightCache.get(cacheKey);
    return cached ? { key: cacheKey, tokens: cached } : null;
  });

  useEffect(() => {
    if (!file.language || flatCodeLines.length === 0 || flatCodeLines.length > MAX_HIGHLIGHT_LINES) {
      return;
    }
    if (highlightCache.has(cacheKey)) {
      return;
    }
    let cancelled = false;
    void highlightFileLines(cacheKey, file.language, shikiTheme, flatCodeLines).then((tokens) => {
      if (!cancelled && tokens) {
        setHighlightEntry({ key: cacheKey, tokens });
      }
    });
    return () => {
      cancelled = true;
    };
  }, [cacheKey, file.language, shikiTheme, flatCodeLines]);

  const highlighted =
    highlightCache.get(cacheKey) ?? (highlightEntry?.key === cacheKey ? highlightEntry.tokens : null);

  const { byLineKey, fileLevel } = useMemo(
    () => groupFindingsForFile(file, findings),
    [file, findings],
  );

  const hunkLineOffsets = useMemo(() => {
    const offsets: number[] = [];
    let acc = 0;
    for (const hunk of file.hunks) {
      offsets.push(acc);
      acc += hunk.lines.length;
    }
    return offsets;
  }, [file.hunks]);

  const status = statusInfo?.status ?? "queued";

  return (
    <article
      id={`file-${encodeURIComponent(file.path)}`}
      className="scroll-mt-16 overflow-hidden border border-border-strong bg-surface-raised"
    >
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-border-strong bg-surface px-4 py-2.5">
        <div className="flex min-w-0 items-center gap-2.5">
          <code className="truncate font-mono text-[13px] font-semibold text-ink">{file.path}</code>
          {file.risk_score >= 60 && (
            <span className="check-stamp border-sev-critical bg-sev-critical-bg px-1.5 py-0.5 font-mono text-[10px] font-semibold text-sev-critical tabular-nums">
              RISK {file.risk_score}
            </span>
          )}
        </div>

        <div className="flex items-center gap-3 font-mono text-[12px] tabular-nums">
          <span>
            <span className="text-patch-add">+{file.additions}</span>{" "}
            <span className="text-sev-critical">-{file.deletions}</span>
          </span>
          {status === "analyzing" && (
            <span className="inline-flex items-center gap-1 text-[11px] text-blueline">
              <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
              Reviewing…
            </span>
          )}
          {status === "done" && (
            <span className="inline-flex items-center gap-1 text-[11px] text-patch-add">
              <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
              {findings.length} shown
            </span>
          )}
          {status === "failed" && (
            <span className="inline-flex items-center gap-1 text-[11px] text-sev-critical">
              <AlertTriangle className="h-3 w-3" aria-hidden="true" />
              Partial failure
            </span>
          )}
        </div>
      </header>

      {status === "failed" && statusInfo?.errorMessage && (
        <div className="border-b border-sev-critical bg-sev-critical-bg px-4 py-2 text-xs text-sev-critical">
          Could not finish reviewing this file: {statusInfo.errorMessage}
        </div>
      )}

      {fileLevel.length > 0 && (
        <div className="border-b border-border-subtle bg-canvas px-4 py-2">
          <p className="mb-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-ink-subtle">
            File-level notes
          </p>
          {fileLevel.map((finding) => (
            <FindingCard
              key={finding.id}
              finding={finding}
              isFocused={focusedFindingId === finding.id}
              onFocus={() => onFocusFinding(finding.id)}
            />
          ))}
        </div>
      )}

      <div className="bg-surface-raised">
        {file.hunks.map((hunk, hunkIdx) => {
          type LineEntry = {
            line: (typeof hunk.lines)[number];
            lineIdx: number;
            flatIndex: number;
            anchoredFindings: Finding[];
          };
          const segments: { lines: LineEntry[]; findings: Finding[] }[] = [];
          let current: LineEntry[] = [];

          hunk.lines.forEach((line, lineIdx) => {
            const flatIndex = (hunkLineOffsets[hunkIdx] ?? 0) + lineIdx;
            const anchorKey = lineAnchorKey(line);
            const anchoredFindings = anchorKey ? (byLineKey.get(anchorKey) ?? []) : [];
            current.push({ line, lineIdx, flatIndex, anchoredFindings });
            if (anchoredFindings.length > 0) {
              segments.push({ lines: current, findings: anchoredFindings });
              current = [];
            }
          });
          if (current.length > 0) {
            segments.push({ lines: current, findings: [] });
          }

          return (
            <Fragment key={`${hunk.header}-${hunkIdx}`}>
              <div className="border-y border-border-subtle bg-blueline-bg px-4 py-1 font-mono text-[11px] text-blueline">
                {hunk.header}
              </div>

              {segments.map((seg, segIdx) => (
                <Fragment key={`${hunkIdx}-seg-${segIdx}`}>
                  <div className="overflow-x-auto bg-surface-raised">
                    <table className="w-full border-collapse font-mono text-[12px] leading-[1.6]">
                      <tbody>
                        {seg.lines.map(({ line, lineIdx, flatIndex }) => {
                          const tokenRow = highlighted?.[flatIndex] ?? null;
                          const rowBg =
                            line.kind === "addition"
                              ? "bg-diff-add-bg text-diff-add-text"
                              : line.kind === "deletion"
                                ? "bg-diff-del-bg text-diff-del-text"
                                : "text-ink-muted";
                          const marker =
                            line.kind === "addition" ? "+" : line.kind === "deletion" ? "-" : " ";

                          return (
                            <tr key={`${hunkIdx}-${lineIdx}`} className={rowBg}>
                              <td className="w-10 select-none px-2 text-right align-top text-[11px] opacity-65 tabular-nums">
                                {line.old_line ?? ""}
                              </td>
                              <td className="w-10 select-none border-r border-border-subtle px-2 text-right align-top text-[11px] opacity-65 tabular-nums">
                                {line.new_line ?? ""}
                              </td>
                              <td className="w-5 select-none pl-2 text-center align-top opacity-80">
                                {marker}
                              </td>
                              <td className="whitespace-pre pr-4 pl-1 align-top">
                                {tokenRow
                                  ? tokenRow.map((tok, tIdx) => (
                                      <span
                                        key={tIdx}
                                        style={tok.color ? { color: tok.color } : undefined}
                                      >
                                        {tok.content}
                                      </span>
                                    ))
                                  : line.content || " "}
                                {line.no_newline_at_eof && (
                                  <span className="ml-2 text-[10px] opacity-60">
                                    (no newline at EOF)
                                  </span>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>

                  {seg.findings.length > 0 && (
                    <div className="min-w-0 border-y border-border-subtle bg-canvas/70 px-3 py-1.5 sm:px-4">
                      {seg.findings.map((finding) => (
                        <FindingCard
                          key={finding.id}
                          finding={finding}
                          isFocused={focusedFindingId === finding.id}
                          onFocus={() => onFocusFinding(finding.id)}
                          originalLines={extractOriginalLines(file, finding)}
                        />
                      ))}
                    </div>
                  )}
                </Fragment>
              ))}
            </Fragment>
          );
        })}
      </div>
    </article>
  );
}
