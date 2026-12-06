"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";

import { apiFetch, formatErrors } from "@/lib/client";

import { useMe } from "../../layout";

function Authorize() {
  const me = useMe();
  const params = useSearchParams();
  const [err, setErr] = useState<string | null>(null);
  const [denied, setDenied] = useState(false);
  const [busy, setBusy] = useState(false);
  const redirectUri = params.get("redirect_uri") ?? "";
  const challenge = params.get("code_challenge") ?? "";
  const state = params.get("state") ?? "";
  const ws = me?.workspaces[0];

  async function allow() {
    if (!ws) return;
    setBusy(true);
    setErr(null);
    try {
      const r = await apiFetch<{ redirect: string }>("/api/desktop/authorize/", {
        method: "POST",
        body: { workspace_id: ws.id, redirect_uri: redirectUri, code_challenge: challenge, state },
      });
      // The server only ever returns a loopback http://127.0.0.1:<port>/callback URL.
      window.location.assign(r.redirect);
    } catch (x) {
      setErr(formatErrors(x));
      setBusy(false);
    }
  }

  if (denied) return <p className="text-sm">Cancelled. You can close this tab.</p>;
  return (
    <div className="flex max-w-md flex-col gap-4">
      <h1 className="text-2xl font-semibold">Connect desktop app</h1>
      <p className="text-sm text-zinc-700">
        A desktop app on this computer is asking to sign in to <strong>{ws?.name}</strong>. It can chat with your agent and,
        only after you approve each one on your PC, open Notepad or Calculator and press media keys. You can revoke it any time
        from Devices.
      </p>
      {err && (
        <p role="alert" className="text-sm text-red-700">
          {err}
        </p>
      )}
      <div className="flex gap-3">
        <button disabled={busy} onClick={allow} className="rounded bg-zinc-900 px-3 py-1 text-white">
          Allow
        </button>
        <button onClick={() => setDenied(true)} className="rounded border border-zinc-400 px-3 py-1">
          Deny
        </button>
      </div>
    </div>
  );
}

export default function AuthorizePage() {
  return (
    <Suspense>
      <Authorize />
    </Suspense>
  );
}
