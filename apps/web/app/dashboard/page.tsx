"use client";

import { useMe } from "./layout";

export default function DashboardHome() {
  const me = useMe();
  return (
    <div className="flex flex-col gap-2">
      <h1 className="text-2xl font-semibold">Welcome{me?.first_name ? `, ${me.first_name}` : ""}</h1>
      <p className="text-sm text-zinc-600">Workspace: {me?.workspaces[0]?.name}</p>
      <p className="text-sm text-zinc-600">Chat and your Personal Agent arrive in the next milestones.</p>
    </div>
  );
}
