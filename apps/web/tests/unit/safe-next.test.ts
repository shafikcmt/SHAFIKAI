import { describe, expect, it } from "vitest";

import { safeNext } from "@/lib/utils";

describe("safeNext", () => {
  it("keeps pages inside the app", () => {
    expect(safeNext("/app/devices?code=BCDF-GHJK")).toBe("/app/devices?code=BCDF-GHJK");
    expect(safeNext("/app")).toBe("/app");
  });

  it("refuses other sites and tricks", () => {
    for (const bad of ["https://evil.example", "//evil.example", "/app//evil.example", "/apps", "/app\\evil", "/login", "", null, undefined, "/app/x?next=https://e.x"]) {
      expect(safeNext(bad)).toBe("/app");
    }
  });
});
