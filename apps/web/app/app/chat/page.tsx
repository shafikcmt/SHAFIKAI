import { redirect } from "next/navigation";

import { ChatApp } from "@/components/chat/chat-app";
import { cookieLocale, getMe, serverAgentClient, serverChatClient } from "@/lib/server-api";

export default async function ChatPage() {
  // Layout and page render in parallel, so the page checks the session too.
  const me = await getMe();
  if (!me) redirect("/login");
  const workspace = me.workspaces[0];
  if (!workspace) redirect("/app");
  const locale = await cookieLocale();
  const [api, agent] = await Promise.all([serverChatClient(), serverAgentClient()]);
  const [conversations, models, persona] = await Promise.all([
    api.listConversations(workspace.id),
    api.models(workspace.id),
    agent.persona(workspace.id),
  ]);
  return (
    <ChatApp
      locale={locale}
      workspaceId={workspace.id}
      canWrite={workspace.role !== "viewer"}
      initialConversations={conversations}
      models={models.models}
      defaultModel={models.default}
      assistant={{ name: persona.name, voice: persona.voice }}
    />
  );
}
