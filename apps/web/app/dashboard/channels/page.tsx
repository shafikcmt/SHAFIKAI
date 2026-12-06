"use client";

import { useEffect, useState } from "react";

import { apiFetch, formatErrors, type LinkCode, type TelegramStatus } from "@/lib/client";

import { useMe } from "../layout";

export default function ChannelsPage() {
  const me = useMe();
  const ws = me?.workspaces[0]?.id;
  const base = `/api/workspaces/${ws}/telegram`;
  const [status, setStatus] = useState<TelegramStatus | null>(null);
  const [code, setCode] = useState<LinkCode | null>(null);
  const [version, setVersion] = useState(0);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!ws) return;
    apiFetch<TelegramStatus>(`${base}/`).then(setStatus);
  }, [ws, base, version]);

  async function generate() {
    setErr(null);
    try {
      setCode(await apiFetch<LinkCode>(`${base}/link-code/`, { method: "POST" }));
    } catch (x) {
      setErr(formatErrors(x));
    }
  }

  async function unlink(id: string) {
    setErr(null);
    try {
      await apiFetch(`${base}/${id}/`, { method: "DELETE" });
      setVersion((v) => v + 1);
    } catch (x) {
      setErr(formatErrors(x));
    }
  }

  if (!status) return <p className="text-sm text-zinc-600">Loading…</p>;
  return (
    <div className="flex max-w-xl flex-col gap-4">
      <h1 className="text-2xl font-semibold">Channels</h1>
      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">Telegram</h2>
        {!status.enabled && <p className="text-sm text-zinc-600">Telegram is not enabled on this server.</p>}
        {status.mode === "mock" && (
          <p className="rounded border border-amber-400 bg-amber-50 p-2 text-sm">Development mode: messages are not sent to real Telegram.</p>
        )}
        {err && <p role="alert" className="text-sm text-red-700">{err}</p>}

        <ul aria-label="Linked Telegram accounts" className="text-sm">
          {status.links.length === 0 && <li className="text-zinc-500">No Telegram account linked.</li>}
          {status.links.map((l) => (
            <li key={l.id} className="flex items-center gap-3 py-1">
              <span>@{l.username || "unknown"}</span>
              <button onClick={() => unlink(l.id)} className="underline">Unlink</button>
            </li>
          ))}
        </ul>

        {status.enabled && (
          <>
            <button onClick={generate} className="self-start rounded bg-zinc-900 px-3 py-2 text-white">
              Generate link code
            </button>
            {code && (
              <div role="status" className="rounded border border-zinc-300 p-3 text-sm" data-testid="link-code-box">
                <p>
                  Send this to the bot within {Math.round(code.expires_in / 60)} minutes (it works once):
                </p>
                <p className="my-1 font-mono text-lg" data-testid="link-code">/link {code.code}</p>
                {code.deep_link && (
                  <a href={code.deep_link} target="_blank" rel="noreferrer" className="underline">
                    Open the bot in Telegram
                  </a>
                )}
              </div>
            )}
          </>
        )}
        <p className="text-xs text-zinc-500">
          Your Telegram chat uses the same agent and the same plan limits. Actions that need approval
          (reminders, notes) are confirmed here in the app, not in Telegram.
        </p>
      </section>
    </div>
  );
}
