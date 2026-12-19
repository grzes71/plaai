import { describe, expect, it } from "vitest";

import { parseError } from "@/lib/api";

describe("parseError", () => {
  it("reads the common backend error format", async () => {
    const response = new Response(
      JSON.stringify({ error: { code: "UNAUTHORIZED", message: "Wymagane zalogowanie" } }),
      { status: 401 },
    );
    const error = await parseError(response);
    expect(error.status).toBe(401);
    expect(error.code).toBe("UNAUTHORIZED");
    expect(error.message).toBe("Wymagane zalogowanie");
  });

  it("handles a non-JSON body", async () => {
    const error = await parseError(new Response("oops", { status: 502 }));
    expect(error.code).toBe("UNKNOWN");
    expect(error.message).toContain("502");
  });
});

describe("provision links", () => {
  it("builds a DOM-safe anchor from a logical provision id", async () => {
    const { provisionAnchor, provisionHref, queryString } = await import("@/lib/api");
    expect(provisionAnchor("DU/1994/414:art-5a:ust-2")).toBe("p-DU-1994-414--art-5a--ust-2");
    expect(provisionHref("abc", "DU/1994/414:art-5")).toBe("/acts/abc#p-DU-1994-414--art-5");
    expect(queryString({ a: "1", b: undefined, c: "" })).toBe("?a=1");
  });
});
