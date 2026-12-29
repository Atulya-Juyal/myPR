import type { Category, DiffLine, Finding, ParsedFile, Severity } from "@/lib/types";

export const SEVERITY_ORDER: readonly Severity[] = ["critical", "high", "medium", "low", "nit"];

export const SEVERITY_RANK: Record<Severity, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
  nit: 4,
};

export const SEVERITY_STYLES: Record<
  Severity,
  { label: string; badgeClass: string; borderClass: string; dotClass: string; textClass: string }
> = {
  critical: {
    label: "Critical",
    badgeClass: "bg-sev-critical-bg text-sev-critical border-sev-critical",
    borderClass: "border-sev-critical",
    dotClass: "bg-sev-critical",
    textClass: "text-sev-critical",
  },
  high: {
    label: "High",
    badgeClass: "bg-sev-high-bg text-sev-high border-sev-high",
    borderClass: "border-sev-high",
    dotClass: "bg-sev-high",
    textClass: "text-sev-high",
  },
  medium: {
    label: "Medium",
    badgeClass: "bg-sev-high-bg text-sev-medium border-sev-medium",
    borderClass: "border-sev-medium",
    dotClass: "bg-sev-medium",
    textClass: "text-sev-medium",
  },
  low: {
    label: "Low",
    badgeClass: "bg-blueline-bg text-blueline border-blueline",
    borderClass: "border-blueline",
    dotClass: "bg-blueline",
    textClass: "text-blueline",
  },
  nit: {
    label: "Nit",
    badgeClass: "bg-surface text-sev-nit border-border-subtle",
    borderClass: "border-border-subtle",
    dotClass: "bg-sev-nit",
    textClass: "text-sev-nit",
  },
};

export const CATEGORY_LABELS: Record<Category, string> = {
  security: "Security",
  bug: "Bug",
  performance: "Performance",
  logic: "Logic",
  "edge-case": "Edge case",
  maintainability: "Maintainability",
};

export function sortFindings(findings: Finding[]): Finding[] {
  return [...findings].sort((a, b) => {
    const sevDiff = SEVERITY_RANK[a.severity] - SEVERITY_RANK[b.severity];
    if (sevDiff !== 0) return sevDiff;
    const fileDiff = a.file_path.localeCompare(b.file_path);
    if (fileDiff !== 0) return fileDiff;
    return (a.line_start ?? 0) - (b.line_start ?? 0);
  });
}

export function highestSeverity(findings: Finding[]): Severity | null {
  let best: Severity | null = null;
  for (const f of findings) {
    if (best === null || SEVERITY_RANK[f.severity] < SEVERITY_RANK[best]) {
      best = f.severity;
    }
  }
  return best;
}

export function lineAnchorKey(line: DiffLine): string | null {
  if (line.kind === "deletion" && line.old_line !== null) {
    return `LEFT:${line.old_line}`;
  }
  if (line.new_line !== null) {
    return `RIGHT:${line.new_line}`;
  }
  return null;
}

export interface AnchoredFileFindings {
  byLineKey: Map<string, Finding[]>;
  fileLevel: Finding[];
}

/**
 * Map a file's findings onto rendered diff lines (`LEFT:{old_line}` / `RIGHT:{new_line}`).
 * Any file-level or unanchored finding falls back to `fileLevel` so nothing is ever hidden.
 */
export function groupFindingsForFile(
  parsedFile: ParsedFile,
  fileFindings: Finding[],
): AnchoredFileFindings {
  const validKeys = new Set<string>();
  for (const hunk of parsedFile.hunks) {
    for (const line of hunk.lines) {
      const key = lineAnchorKey(line);
      if (key) validKeys.add(key);
    }
  }

  const byLineKey = new Map<string, Finding[]>();
  const fileLevel: Finding[] = [];

  for (const finding of sortFindings(fileFindings)) {
    if (finding.is_file_level || finding.line_end === null) {
      fileLevel.push(finding);
      continue;
    }
    const anchorKey = `${finding.side}:${finding.line_end}`;
    if (!validKeys.has(anchorKey)) {
      fileLevel.push(finding);
      continue;
    }
    const bucket = byLineKey.get(anchorKey) ?? [];
    bucket.push(finding);
    byLineKey.set(anchorKey, bucket);
  }

  return { byLineKey, fileLevel };
}

export function formatLineLabel(finding: Finding): string {
  if (finding.is_file_level || finding.line_start === null) {
    return "File-level";
  }
  const sidePrefix = finding.side === "LEFT" ? "Old " : "";
  if (finding.line_end !== null && finding.line_end !== finding.line_start) {
    return `${sidePrefix}L${finding.line_start}–L${finding.line_end}`;
  }
  return `${sidePrefix}L${finding.line_start}`;
}

export function formatGitHubSuggestion(patch: string): string {
  return `\`\`\`suggestion\n${patch}\n\`\`\``;
}
