"use client";

import { useEffect, useState } from "react";

import { apiFetch, formatErrors, type DeviceList } from "@/lib/client";

import { useMe } from "../layout";

export default function DevicesPage() {
  const me = useMe();
  const ws = me?.workspaces[0]?.id;
  const [data, setData] = useState<DeviceList | null>(null);
  const [version, setVersion] = useState(0);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!ws) return;
    apiFetch<DeviceList>(`/api/workspaces/${ws}/devices/`).then(setData);
  }, [ws, version]);

  async function revoke(id: string) {
    setErr(null);
    try {
      await apiFetch(`/api/workspaces/${ws}/devices/${id}/`, { method: "DELETE" });
      setVersion((v) => v + 1);
    } catch (x) {
      setErr(formatErrors(x));
    }
  }

  if (!data) return <p className="text-sm text-zinc-600">Loading…</p>;
  const active = data.devices.filter((d) => !d.revoked_at);
  return (
    <div className="flex max-w-xl flex-col gap-4">
      <h1 className="text-2xl font-semibold">Devices</h1>
      <p className="text-sm text-zinc-700">
        Desktop devices in use: {data.active} of {data.limit} on your plan. Revoking a device signs it out immediately.
      </p>
      {err && (
        <p role="alert" className="text-sm text-red-700">
          {err}
        </p>
      )}
      <ul aria-label="Desktop devices" className="text-sm">
        {active.length === 0 && <li className="text-zinc-500">No desktop device is signed in.</li>}
        {active.map((d) => (
          <li key={d.id} className="flex items-center gap-3 py-1">
            <span className="flex-1">
              {d.name} <span className="text-zinc-500">({d.platform}{d.online ? ", online" : ""})</span>
            </span>
            <button onClick={() => revoke(d.id)} className="underline" aria-label={`Revoke ${d.name}`}>
              Revoke
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
