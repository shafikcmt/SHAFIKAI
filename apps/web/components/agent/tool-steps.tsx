"use client";

import { createAgentClient, type ApprovalStatus, type ToolStep } from "@shafik/api-client";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { t, type Locale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const api = createAgentClient();

/** Approve / Reject for one pending tool call. Shows the outcome once decided. */
export function ApprovalActions({
  locale,
  workspaceId,
  approvalId,
  initialStatus = "pending",
  onDecided,
}: {
  locale: Locale;
  workspaceId: string;
  approvalId: string;
  initialStatus?: ApprovalStatus;
  onDecided?: (status: ApprovalStatus, result: string) => void;
}) {
  const [status, setStatus] = useState<ApprovalStatus>(initialStatus);
  const [result, setResult] = useState("");
  const [busy, setBusy] = useState(false);

  async function decide(approve: boolean) {
    setBusy(true);
    try {
      const res = approve ? await api.approve(workspaceId, approvalId) : await api.reject(workspaceId, approvalId);
      setStatus(res.status);
      setResult(res.result);
      onDecided?.(res.status, res.result);
    } finally {
      setBusy(false);
    }
  }

  if (status !== "pending") {
    return (
      <p className={cn("text-xs", status === "executed" ? "text-success" : status === "failed" ? "text-danger" : "text-muted")}>
        {t(locale, `approval_${status}`)}
        {result ? ` · ${result}` : ""}
      </p>
    );
  }
  return (
    <div className="flex gap-2">
      <Button size="sm" disabled={busy} onClick={() => decide(true)}>
        {t(locale, "approve")}
      </Button>
      <Button size="sm" variant="outline" disabled={busy} onClick={() => decide(false)}>
        {t(locale, "reject")}
      </Button>
    </div>
  );
}

export function ToolSteps({ locale, workspaceId, steps }: { locale: Locale; workspaceId: string; steps: ToolStep[] }) {
  if (!steps.length) return null;
  return (
    <ul className="mb-2 flex flex-col gap-2" aria-label={t(locale, "toolSteps")}>
      {steps.map((s, i) => (
        <li key={s.approval_id ?? `${s.tool}-${i}`} className="rounded-lg border border-line bg-surface px-3 py-2 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={cn(
                "rounded px-1.5 py-0.5 font-mono text-[11px] uppercase",
                s.risk === "read" ? "bg-raised text-accent-soft" : "bg-raised text-violet",
              )}
            >
              {s.risk ?? "?"}
            </span>
            <span className="text-fg">{s.summary ?? s.tool}</span>
          </div>
          {s.status === "needs_approval" && s.approval_id ? (
            <div className="mt-2">
              <ApprovalActions locale={locale} workspaceId={workspaceId} approvalId={s.approval_id} />
            </div>
          ) : (
            <p className={cn("mt-1 whitespace-pre-wrap text-xs", s.status === "error" ? "text-danger" : "text-muted")}>
              {s.result}
            </p>
          )}
        </li>
      ))}
    </ul>
  );
}
