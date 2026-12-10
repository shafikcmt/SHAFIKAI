import { render, screen } from "@testing-library/react";

import { HealthStatus } from "@/components/health-status";

describe("HealthStatus", () => {
  it("shows API ok when backend is healthy", () => {
    render(<HealthStatus result={{ reachable: true, health: { status: "ok", db: "ok", redis: "ok" } }} />);
    expect(screen.getByTestId("api-status")).toHaveTextContent("API: ok");
  });

  it("shows degraded when a dependency fails", () => {
    render(<HealthStatus result={{ reachable: true, health: { status: "degraded", db: "ok", redis: "error" } }} />);
    expect(screen.getByTestId("api-status")).toHaveTextContent("API: degraded");
    expect(screen.getByText("error")).toBeInTheDocument();
  });

  it("renders Bangla labels", () => {
    render(<HealthStatus locale="bn" result={{ reachable: false, error: "fetch failed" }} />);
    expect(screen.getByText("সিস্টেমের অবস্থা")).toBeInTheDocument();
    expect(screen.getByTestId("api-status")).toHaveTextContent("সংযোগ নেই");
  });
});
