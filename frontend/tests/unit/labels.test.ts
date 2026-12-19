import { describe, expect, it } from "vitest";

import { issueStatusLabels, issueTypeLabels, jobStatusLabels, label } from "@/lib/labels";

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
