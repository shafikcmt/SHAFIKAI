"use client";

import { ProviderKeys } from "@/components/provider-keys";

import { useMe } from "../layout";

export default function SettingsPage() {
  const me = useMe();
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-2xl font-semibold">Settings</h1>
      <dl className="grid grid-cols-[8rem_1fr] gap-2 text-sm">
        <dt className="text-zinc-600">Email</dt>
        <dd data-testid="settings-email">{me?.email}</dd>
        <dt className="text-zinc-600">Workspaces</dt>
        <dd>{me?.workspaces.map((w) => w.name).join(", ")}</dd>
      </dl>
      {me?.workspaces[0] && <ProviderKeys workspaceId={me.workspaces[0].id} />}
    </div>
  );
}
