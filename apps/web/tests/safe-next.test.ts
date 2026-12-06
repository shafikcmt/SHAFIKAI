import { describe, expect, it } from "vitest";

import { safeNext } from "@/lib/client";

describe("safeNext", () => {
  it("allows same-origin relative paths", () => {
    expect(safeNext("/dashboard/desktop/authorize?x=1")).toBe("/dashboard/desktop/authorize?x=1");
  });
  it.each(["//evil.example", "https://evil.example", "javascript:alert(1)", "/\\evil.example", "", null, undefined, "/a\nb"])(
    "rejects %s",
    (v) => {
      expect(safeNext(v as string | null | undefined)).toBe("/dashboard");
    },
  );
});
