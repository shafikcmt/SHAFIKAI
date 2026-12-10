import { redirect } from "next/navigation";

import { DevicesApp } from "@/components/devices/devices-app";
import { cookieLocale, getMe, serverDevicesClient } from "@/lib/server-api";

export default async function DevicesPage({ searchParams }: { searchParams: Promise<{ code?: string }> }) {
  const code = ((await searchParams).code ?? "").replace(/[^A-Za-z-]/g, "").slice(0, 9);
  const me = await getMe();
  if (!me) redirect("/login");
  const workspace = me.workspaces[0];
  if (!workspace) redirect("/app");
  const locale = await cookieLocale();
  const devices = await (await serverDevicesClient()).list(workspace.id);
  return <DevicesApp locale={locale} workspaceId={workspace.id} initial={devices} initialCode={code} />;
}
