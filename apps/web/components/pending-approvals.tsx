"use client";

import { apiFetch, type Approval } from "@/lib/client";

export function describeApproval(a: Pick<Approval, "tool" | "args">): string {
  const labels: Record<string, string> = {
    reminder_create: "Create reminder",
    note_create: "Create note",
    device_action: "On your PC",
  };
  const detail = Object.values(a.args)
    .filter((v) => typeof v === "string" && v)
    .join(" — ");
  return `${labels[a.tool] ?? a.tool}: ${detail}`;
}

/** Non-read agent actions wait here until a person approves them. */
export function PendingApprovals({
  workspaceId,
  approvals,
  onDecided,
}: {
  workspaceId: string;
  approvals: Approval[];
  onDecided: () => void;
}) {
  async function decide(id: string, verb: "approve" | "reject") {
    await apiFetch(`/api/workspaces/${workspaceId}/approvals/${id}/${verb}/`, { method: "POST" });
    onDecided();
  }
  if (approvals.length === 0) return null;
  return (
    <ul aria-label="Pending approvals" className="space-y-2">
      {approvals.map((a) => (
        <li key={a.id} className="flex items-center gap-3 rounded border border-amber-400 bg-amber-50 p-3 text-sm">
          <span className="flex-1">{describeApproval(a)}</span>
          {a.tool === "device_action" ? (
            <span className="text-xs text-zinc-700">Approve on your PC (desktop app)</span>
          ) : (
            <button onClick={() => decide(a.id, "approve")} className="rounded bg-zinc-900 px-3 py-1 text-white">
              Approve
            </button>
          )}
          <button onClick={() => decide(a.id, "reject")} className="rounded border border-zinc-400 px-3 py-1">
            Reject
          </button>
        </li>
      ))}
    </ul>
  );
}
