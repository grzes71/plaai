import { describe, expect, it } from "vitest";

import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import {
  analysisStatusLabels,
  changedByLabels,
  inForceLabels,
  ingestionStatusLabels,
  issueStatusLabels,
  issueTypeLabels,
  jobStatusLabels,
  label,
  parseQualityLabels,
  quoteStatusLabels,
  referenceTypeLabels,
  resolutionStatusLabels,
  textKindLabels,
} from "@/lib/labels";

describe("labels", () => {
  it("translates known values and falls back to the raw value", () => {
    expect(label(jobStatusLabels, "QUEUED")).toBe("W kolejce");
    expect(label(jobStatusLabels, "SOMETHING_NEW")).toBe("SOMETHING_NEW");
  });

  it("covers every issue status from docs/SCORING.md", () => {
    const statuses = [
      "NEW",
      "UNDER_REVIEW",
      "CONFIRMED",
      "LIKELY",
      "NEEDS_HUMAN_REVIEW",
      "REJECTED",
      "RESOLVED",
      "STALE",
    ];
    expect(Object.keys(issueStatusLabels).sort()).toEqual(statuses.sort());
  });

  it("has ten issue types", () => {
    expect(Object.keys(issueTypeLabels)).toHaveLength(10);
  });
});

describe("labels cover every backend enum shown in the UI", () => {
  const schema = JSON.parse(
    readFileSync(resolve(__dirname, "../../../backend/openapi.json"), "utf-8"),
  ) as { components: { schemas: Record<string, { enum?: string[] }> } };
  const cases: [string, Record<string, string>][] = [
    ["IssueStatus", issueStatusLabels],
    ["AnalysisStatus", analysisStatusLabels],
    ["ResolutionStatus", resolutionStatusLabels],
    ["ReferenceType", referenceTypeLabels],
    ["TextKind", textKindLabels],
    ["ParseQuality", parseQualityLabels],
    ["IngestionStatus", ingestionStatusLabels],
    ["InForce", inForceLabels],
    ["QuoteStatus", quoteStatusLabels],
    ["ChangedBy", changedByLabels],
  ];
  it.each(cases)("%s", (name, labels) => {
    const values = schema.components.schemas[name]?.enum;
    expect(values, `${name} missing in openapi.json`).toBeDefined();
    expect(Object.keys(labels).sort()).toEqual([...values!].sort());
  });
});
