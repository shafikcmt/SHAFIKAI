import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { HealthStatus } from "@/components/health-status";
import { healthLabel } from "@/lib/api";

describe("health status", () => {
  it("shows API: ok when healthy", () => {
    render(<HealthStatus health={{ status: "ok", db: "ok", redis: "ok" }} />);
    expect(screen.getByTestId("api-health")).toHaveTextContent("API: ok");
  });
  it("shows unavailable when the API is unreachable", () => {
    expect(healthLabel(null)).toBe("API: unavailable");
    render(<HealthStatus health={null} />);
    expect(screen.getByTestId("api-health")).toHaveTextContent("API: unavailable");
  });
});
