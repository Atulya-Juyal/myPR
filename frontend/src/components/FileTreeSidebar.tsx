"use client";

import { AlertTriangle, Loader2, Lock } from "lucide-react";
import { PipelineStepper } from "@/components/PipelineStepper";
import type { ReviewState } from "@/hooks/useReviewStream";
import { highestSeverity, SEVERITY_STYLES } from "@/lib/diff-utils";
import type { Finding } from "@/lib/types";

interface FileTreeSidebarProps {
  state: ReviewState;
  findingsByFile: Map<string, Finding[]>;
  activeFilePath: string | null;
  onSelectFile: (path: string) => void;
}

export function FileTreeSidebar({
  state,
  findingsByFile,
  activeFilePath,
  onSelectFile,
}: FileTreeSidebarProps) {
  return (
    <aside
      aria-label="Changed files and dispatch log"
      className="flex flex-col justify-between gap-6 border-b border-border-strong bg-surface p-4 lg:sticky lg:top-[53px] lg:h-[calc(100vh-53px)] lg:overflow-y-auto lg:border-r lg:border-b-0"
    >
      <div className="flex flex-col gap-5">
        {/* Indexed Sheets */}
        <div className="flex flex-col gap-2">
          <div className="flex items-center justify-between border-b border-border-subtle pb-1.5 font-mono text-[11px] font-semibold uppercase tracking-wider text-ink-subtle">
            <span>Sheet index</span>
            <span className="tabular-nums">{state.files.length}</span>
          </div>

          <nav className="flex flex-col border border-border-subtle bg-surface-raised" aria-label="Changed files">
            {state.files.map((file, idx) => {
              const status = state.fileStatuses[file.path]?.status ?? "queued";
              const fileFindings = findingsByFile.get(file.path) ?? [];
              const topSev = highestSeverity(fileFindings);
              const isSelected = activeFilePath === file.path;

              const segments = file.path.split("/");
              const fileName = segments.pop() ?? file.path;
              const dirName = segments.join("/");

              return (
                <button
                  key={file.path}
                  type="button"
                  onClick={() => onSelectFile(file.path)}
                  className={`flex w-full cursor-pointer flex-col gap-1 px-3 py-2.5 text-left transition-colors ${
                    idx < state.files.length - 1 ? "border-b border-border-subtle" : ""
                  } ${
                    isSelected
                      ? "bg-blueline-bg text-ink"
                      : "text-ink-muted hover:bg-canvas hover:text-ink"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex min-w-0 items-center gap-1.5">
                      {status === "analyzing" && (
                        <Loader2
                          className="h-3 w-3 shrink-0 animate-spin text-blueline"
                          aria-label="Analyzing"
                        />
                      )}
                      {status === "failed" && (
                        <AlertTriangle
                          className="h-3 w-3 shrink-0 text-sev-critical"
                          aria-label="Failed"
                        />
                      )}
                      <span
                        className="truncate font-mono text-[12px] font-semibold text-ink"
                        title={file.path}
                      >
                        {fileName}
                      </span>
                    </span>

                    {fileFindings.length > 0 && topSev && (
                      <span
                        className={`check-stamp shrink-0 px-1.5 py-0.5 font-mono text-[10px] font-semibold tabular-nums ${SEVERITY_STYLES[topSev].badgeClass}`}
                      >
                        {fileFindings.length}
                      </span>
                    )}
                  </div>

                  <div className="flex items-center justify-between gap-2 font-mono text-[11px] tabular-nums">
                    <span className="truncate text-ink-subtle">{dirName || "/"}</span>
                    <span className="shrink-0">
                      <span className="text-patch-add">+{file.additions}</span>{" "}
                      <span className="text-sev-critical">-{file.deletions}</span>
                    </span>
                  </div>
                </button>
              );
            })}
          </nav>
        </div>

        {/* Excluded Files */}
        {state.skippedFiles.length > 0 && (
          <div className="flex flex-col gap-2">
            <span className="border-b border-border-subtle pb-1.5 font-mono text-[11px] font-semibold uppercase tracking-wider text-ink-subtle">
              Excluded ({state.skippedFiles.length})
            </span>
            <div className="space-y-1">
              {state.skippedFiles.map((sf) => (
                <div
                  key={sf.path}
                  title={sf.reason}
                  className="flex items-center gap-2 border border-border-subtle bg-canvas px-2.5 py-1.5"
                >
                  <Lock className="h-3 w-3 shrink-0 text-ink-subtle" aria-hidden="true" />
                  <span className="truncate font-mono text-[11px] text-ink-subtle">{sf.path}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Dispatch Log / Pipeline Progress */}
      <PipelineStepper state={state} />
    </aside>
  );
}
