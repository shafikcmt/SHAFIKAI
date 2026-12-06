"use client";

import { useEffect, useState } from "react";

import { apiFetch, formatErrors, type Credential, type Usage, type VoiceUsage } from "@/lib/client";
import { formatMinutes } from "@/lib/voice";

const PROVIDERS = ["openai", "anthropic"];

export function ProviderKeys({ workspaceId }: { workspaceId: string }) {
  const base = `/api/workspaces/${workspaceId}`;
  const [creds, setCreds] = useState<Credential[]>([]);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [voice, setVoice] = useState<VoiceUsage | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const [version, setVersion] = useState(0);
  const load = () => setVersion((v) => v + 1);
  useEffect(() => {
    apiFetch<Credential[]>(`${base}/credentials/`).then(setCreds).catch(() => setCreds([]));
    apiFetch<Usage>(`${base}/usage/`).then(setUsage).catch(() => setUsage(null));
    apiFetch<VoiceUsage>(`${base}/voice/usage/`).then(setVoice).catch(() => setVoice(null));
  }, [base, version]);

  async function save(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const v = Object.fromEntries(new FormData(form)) as Record<string, string>;
    setErr(null);
    try {
      await apiFetch(`${base}/credentials/`, { method: "POST", body: v });
      form.reset(); // the key is never kept in the page after saving
      setMsg("Key saved.");
      load();
    } catch (x) {
      setErr(formatErrors(x));
    }
  }

  async function test(provider: string) {
    const r = await apiFetch<{ ok: boolean; detail?: string }>(`${base}/credentials/${provider}/test/`, { method: "POST" });
    setMsg(r.ok ? `${provider}: key works.` : `${provider}: ${r.detail}`);
  }

  async function remove(provider: string) {
    await apiFetch(`${base}/credentials/${provider}/`, { method: "DELETE" });
    setMsg(`${provider} key deleted.`);
    load();
  }

  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-lg font-semibold">Your API keys (BYOK)</h2>
      <p className="text-sm text-zinc-600">
        Keys are encrypted on the server and never shown again after saving. Calls using your key do not use your plan allowance.
      </p>
      <ul className="text-sm">
        {creds.map((c) => (
          <li key={c.provider} className="flex items-center gap-2 py-1">
            <span className="w-24 font-medium">{c.provider}</span>
            <span className="text-zinc-600">…{c.last4}</span>
            <button onClick={() => test(c.provider)} className="underline">Test</button>
            <button onClick={() => remove(c.provider)} className="underline">Delete</button>
          </li>
        ))}
        {creds.length === 0 && <li className="text-zinc-500">No keys saved.</li>}
      </ul>
      <form onSubmit={save} className="flex gap-2">
        <select name="provider" aria-label="Provider" className="rounded border border-zinc-300 px-2">
          {PROVIDERS.map((p) => (
            <option key={p}>{p}</option>
          ))}
        </select>
        <input name="api_key" type="password" autoComplete="off" required aria-label="API key" placeholder="API key" className="flex-1 rounded border border-zinc-300 px-3 py-2" />
        <button className="rounded bg-zinc-900 px-3 py-2 text-white">Save key</button>
      </form>
      {msg && <p role="status" className="text-sm text-green-800">{msg}</p>}
      {err && <p role="alert" className="text-sm text-red-700">{err}</p>}
      {usage && (
        <div className="text-sm" data-testid="usage">
          <h2 className="text-lg font-semibold">Usage ({usage.plan} plan)</h2>
          <p>Today: {usage.daily_tokens.used.toLocaleString()} / {usage.daily_tokens.limit.toLocaleString()} tokens · {usage.daily_messages.used} / {usage.daily_messages.limit} messages</p>
          <p>This month: {usage.monthly_tokens.used.toLocaleString()} / {usage.monthly_tokens.limit.toLocaleString()} tokens</p>
          {voice && <p data-testid="voice-usage">Voice this month: {formatMinutes(voice.used_seconds)} / {formatMinutes(voice.limit_seconds)} minutes</p>}
        </div>
      )}
    </section>
  );
}
