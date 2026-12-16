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
