import { redirect } from "next/navigation";

import { TasksBoard } from "@/components/agent/tasks-board";
import { cookieLocale, getMe, serverAgentClient } from "@/lib/server-api";

export default async function TasksPage() {
  // Layout and page render in parallel, so the page checks the session too.
  const me = await getMe();
  if (!me) redirect("/login");
  const workspace = me.workspaces[0];
  if (!workspace) redirect("/app");
  const locale = await cookieLocale();
  const api = await serverAgentClient();
  const [approvals, reminders, notes, digest] = await Promise.all([
    api.approvals(workspace.id, "pending"),
    api.reminders(workspace.id, true),
    api.notes(workspace.id),
    api.digest(workspace.id),
  ]);
  return (
    <TasksBoard
      locale={locale}
      workspaceId={workspace.id}
      canEdit={workspace.role !== "viewer"}
      approvals={approvals}
      reminders={reminders}
      notes={notes}
      digest={digest}
    />
  );
}
