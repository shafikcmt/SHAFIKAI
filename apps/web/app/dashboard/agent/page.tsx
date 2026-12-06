"use client";

import { useEffect, useState } from "react";

import { apiFetch, formatErrors, type Digest, type Persona } from "@/lib/client";

import { useMe } from "../layout";

export default function AgentSettingsPage() {
  const me = useMe();
  const ws = me?.workspaces[0]?.id;
  const base = `/api/workspaces/${ws}`;
  const [persona, setPersona] = useState<Persona | null>(null);
  const [digests, setDigests] = useState<Digest[]>([]);
  const [version, setVersion] = useState(0);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!ws) return;
    apiFetch<Persona>(`${base}/persona/`).then(setPersona);
    apiFetch<Digest[]>(`${base}/digests/`).then(setDigests);
  }, [ws, base, version]);

  async function save(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setErr(null);
    try {
      await apiFetch(`${base}/persona/`, {
        method: "PUT",
        body: {
          name: f.get("name"),
          personality: f.get("personality"),
          language: f.get("language"),
          digest_enabled: f.get("digest_enabled") === "on",
        },
      });
      setMsg("Saved.");
      setVersion((v) => v + 1);
    } catch (x) {
      setErr(formatErrors(x));
    }
  }

  async function digestNow() {
    await apiFetch(`${base}/digests/`, { method: "POST" });
    setVersion((v) => v + 1);
  }

  if (!persona) return <p className="text-sm text-zinc-600">Loading…</p>;
  return (
    <div className="flex max-w-xl flex-col gap-4">
      <h1 className="text-2xl font-semibold">Your agent</h1>
      <form key={version} onSubmit={save} className="flex flex-col gap-3">
        <label className="flex flex-col gap-1 text-sm">
          Name
          <input name="name" defaultValue={persona.name} required maxLength={60} className="rounded border border-zinc-300 px-3 py-2" />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          Personality
          <textarea name="personality" defaultValue={persona.personality} maxLength={1000} className="rounded border border-zinc-300 px-3 py-2" />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          Language
          <select name="language" defaultValue={persona.language} className="rounded border border-zinc-300 px-3 py-2">
            <option value="en">English</option>
            <option value="bn">বাংলা (Bangla)</option>
          </select>
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" name="digest_enabled" defaultChecked={persona.digest_enabled} />
          Send me a daily digest
        </label>
        <button className="self-start rounded bg-zinc-900 px-3 py-2 text-white">Save</button>
        {msg && <p role="status" className="text-sm text-green-800">{msg}</p>}
        {err && <p role="alert" className="text-sm text-red-700">{err}</p>}
      </form>
      <section className="flex flex-col gap-2">
        <div className="flex items-center gap-3">
          <h2 className="text-lg font-semibold">Digests</h2>
          <button onClick={digestNow} className="rounded border border-zinc-300 px-2 py-1 text-sm">
            Generate now
          </button>
        </div>
        {digests.length === 0 && <p className="text-sm text-zinc-500">No digests yet.</p>}
        {digests.map((d) => (
          <pre key={d.id} className="whitespace-pre-wrap rounded bg-zinc-50 p-3 text-sm">{d.content}</pre>
        ))}
      </section>
    </div>
  );
}
