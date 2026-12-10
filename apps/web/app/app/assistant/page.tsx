import { redirect } from "next/navigation";

import { MemoryList } from "@/components/agent/memory-list";
import { PersonaForm } from "@/components/agent/persona-form";
import { cookieLocale, getMe, serverAgentClient } from "@/lib/server-api";

export default async function AssistantPage() {
  // Layout and page render in parallel, so the page checks the session too.
  const me = await getMe();
  if (!me) redirect("/login");
  const workspace = me.workspaces[0];
  if (!workspace) redirect("/app");
  const locale = await cookieLocale();
  const api = await serverAgentClient();
  const [persona, memory] = await Promise.all([api.persona(workspace.id), api.memory(workspace.id)]);
  const canEdit = workspace.role !== "viewer";
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <PersonaForm locale={locale} workspaceId={workspace.id} persona={persona} />
      <MemoryList locale={locale} workspaceId={workspace.id} initial={memory} canEdit={canEdit} />
    </div>
  );
}
