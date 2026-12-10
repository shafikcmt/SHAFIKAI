import { redirect } from "next/navigation";

import { ChatApp } from "@/components/chat/chat-app";
import { cookieLocale, getMe, serverChatClient } from "@/lib/server-api";

export default async function ChatPage() {
  // Layout and page render in parallel, so the page checks the session too.
  const me = await getMe();
  if (!me) redirect("/login");
  const workspace = me.workspaces[0];
  if (!workspace) redirect("/app");
  const locale = await cookieLocale();
  const api = await serverChatClient();
  const [conversations, models] = await Promise.all([
    api.listConversations(workspace.id),
    api.models(workspace.id),
  ]);
  return (
    <ChatApp
      locale={locale}
      workspaceId={workspace.id}
      canWrite={workspace.role !== "viewer"}
      initialConversations={conversations}
      models={models.models}
      defaultModel={models.default}
    />
  );
}
