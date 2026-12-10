import { redirect } from "next/navigation";

import { KnowledgeBase } from "@/components/skills/knowledge-base";
import { SampleReplies } from "@/components/skills/sample-replies";
import { SkillsManager } from "@/components/skills/skills-manager";
import { cookieLocale, getMe, serverSkillsClient } from "@/lib/server-api";

export default async function SkillsPage() {
  // Layout and page render in parallel, so the page checks the session too.
  const me = await getMe();
  if (!me) redirect("/login");
  const workspace = me.workspaces[0];
  if (!workspace) redirect("/app");
  const locale = await cookieLocale();
  const api = await serverSkillsClient();
  const [skills, templates, documents, samples] = await Promise.all([
    api.skills(workspace.id),
    api.templates(workspace.id),
    api.documents(workspace.id),
    api.samples(workspace.id),
  ]);
  const canEdit = workspace.role !== "viewer";
  return (
    <div className="flex flex-col gap-6">
      <SkillsManager
        locale={locale}
        workspaceId={workspace.id}
        canEdit={canEdit}
        initial={skills}
        templates={templates}
      />
      <div className="grid gap-6 lg:grid-cols-2">
        <KnowledgeBase locale={locale} workspaceId={workspace.id} canEdit={canEdit} initial={documents} />
        <SampleReplies locale={locale} workspaceId={workspace.id} canEdit={canEdit} initial={samples} />
      </div>
    </div>
  );
}
