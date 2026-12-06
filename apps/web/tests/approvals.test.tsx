import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { PendingApprovals, describeApproval } from "@/components/pending-approvals";

describe("PendingApprovals", () => {
  it("describes write tools in plain language", () => {
    expect(describeApproval({ tool: "reminder_create", args: { text: "call mom" } })).toBe(
      "Create reminder: call mom",
    );
  });
  it("renders nothing when there are no pending actions", () => {
    const { container } = render(<PendingApprovals workspaceId="w" approvals={[]} onDecided={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });
  it("offers Approve and Reject for each pending action", () => {
    render(
      <PendingApprovals
        workspaceId="w"
        approvals={[{ id: "1", tool: "note_create", risk: "write", args: { body: "milk" }, status: "pending" }]}
        onDecided={vi.fn()}
      />,
    );
    expect(screen.getByRole("button", { name: "Approve" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject" })).toBeInTheDocument();
    expect(screen.getByText("Create note: milk")).toBeInTheDocument();
  });
});
