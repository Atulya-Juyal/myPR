import { describe, expect, it } from "vitest";
import {
  formatGitHubSuggestion,
  formatLineLabel,
  groupFindingsForFile,
  highestSeverity,
  sortFindings,
} from "@/lib/diff-utils";
import type { Finding, ParsedFile } from "@/lib/types";

const sampleFile: ParsedFile = {
  path: "app/auth.py",
  previous_path: null,
  status: "modified",
  language: "python",
  additions: 2,
  deletions: 1,
  risk_score: 85,
  hunks: [
    {
      header: "@@ -1,2 +1,3 @@",
      old_start: 1,
      old_count: 2,
      new_start: 1,
      new_count: 3,
      lines: [
        { kind: "context", content: "import os", old_line: 1, new_line: 1, no_newline_at_eof: false },
        { kind: "deletion", content: "old()", old_line: 2, new_line: null, no_newline_at_eof: false },
        { kind: "addition", content: "new_a()", old_line: null, new_line: 2, no_newline_at_eof: false },
        { kind: "addition", content: "new_b()", old_line: null, new_line: 3, no_newline_at_eof: false },
      ],
    },
  ],
};

function makeFinding(overrides: Partial<Finding>): Finding {
  return {
    id: "f1",
    file_path: "app/auth.py",
    hunk_header: "",
    line_start: 2,
    line_end: 3,
    side: "RIGHT",
    severity: "high",
    category: "security",
    title: "Test finding",
    explanation: "Explanation text",
    evidence_snippet: "",
    suggested_patch: "safe()",
    confidence: 0.9,
    is_file_level: false,
    ...overrides,
  };
}

describe("diff-utils", () => {
  it("anchors RIGHT/LEFT findings and routes unanchored/file-level items to fileLevel", () => {
    const fRight = makeFinding({ id: "r", side: "RIGHT", line_start: 2, line_end: 3 });
    const fLeft = makeFinding({ id: "l", side: "LEFT", line_start: 2, line_end: 2 });
    const fFile = makeFinding({ id: "fl", is_file_level: true, line_start: null, line_end: null });
    const fMissing = makeFinding({ id: "m", side: "RIGHT", line_start: 99, line_end: 99 });

    const grouped = groupFindingsForFile(sampleFile, [fRight, fLeft, fFile, fMissing]);
    expect(grouped.byLineKey.get("RIGHT:3")?.map((f) => f.id)).toEqual(["r"]);
    expect(grouped.byLineKey.get("LEFT:2")?.map((f) => f.id)).toEqual(["l"]);
    expect(grouped.fileLevel.map((f) => f.id)).toEqual(["fl", "m"]);
  });

  it("sorts by severity and formats line labels and GitHub suggestions", () => {
    const sorted = sortFindings([
      makeFinding({ id: "low", severity: "low" }),
      makeFinding({ id: "crit", severity: "critical" }),
    ]);
    expect(sorted.map((f) => f.id)).toEqual(["crit", "low"]);
    expect(highestSeverity(sorted)).toBe("critical");
    expect(formatLineLabel(makeFinding({ line_start: 10, line_end: 12 }))).toBe("L10–L12");
    expect(formatLineLabel(makeFinding({ side: "LEFT", line_start: 4, line_end: 4 }))).toBe("Old L4");
    expect(formatLineLabel(makeFinding({ is_file_level: true, line_start: null }))).toBe("File-level");
    expect(formatGitHubSuggestion("const x = 1;")).toBe("```suggestion\nconst x = 1;\n```");
  });
});
