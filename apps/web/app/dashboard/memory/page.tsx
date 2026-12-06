"use client";

import { useEffect, useState } from "react";

import { apiFetch, formatErrors, type MemoryItem } from "@/lib/client";

import { useMe } from "../layout";

export default function MemoryPage() {
  const me = useMe();
  const ws = me?.workspaces[0]?.id;
  const base = `/api/workspaces/${ws}/memory`;
  const [items, setItems] = useState<MemoryItem[]>([]);
  const [version, setVersion] = useState(0);
  const [editing, setEditing] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const reload = () => setVersion((v) => v + 1);

  useEffect(() => {
    if (!ws) return;
    apiFetch<MemoryItem[]>(`${base}/`).then(setItems);
  }, [ws, base, version]);

  async function run(fn: () => Promise<unknown>) {
    setErr(null);
    try {
      await fn();
      reload();
    } catch (x) {
      setErr(formatErrors(x));
    }
  }

  async function exportAll() {
    const data = await apiFetch<unknown>(`${base}/export/`);
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: "memories.json" });
    a.click();
    URL.revokeObjectURL(url);
  }

  const proposed = items.filter((i) => i.status === "proposed");
  const saved = items.filter((i) => i.status === "saved");

  return (
    <div className="flex max-w-2xl flex-col gap-4">
      <div className="flex items-center gap-3">
        <h1 className="text-2xl font-semibold">Memory</h1>
        <button onClick={exportAll} className="rounded border border-zinc-300 px-2 py-1 text-sm">
          Export
        </button>
      </div>
      {err && <p role="alert" className="text-sm text-red-700">{err}</p>}

      {proposed.length > 0 && (
        <section aria-label="Suggested memories" className="flex flex-col gap-2">
          <h2 className="text-lg font-semibold">Suggested by your agent</h2>
          {proposed.map((m) => (
            <div key={m.id} className="flex items-center gap-3 rounded border border-amber-400 bg-amber-50 p-3 text-sm">
              <span className="flex-1">{m.content}</span>
              <button onClick={() => run(() => apiFetch(`${base}/${m.id}/accept/`, { method: "POST" }))} className="rounded bg-zinc-900 px-3 py-1 text-white">
                Save
              </button>
              <button onClick={() => run(() => apiFetch(`${base}/${m.id}/`, { method: "DELETE" }))} className="rounded border border-zinc-400 px-3 py-1">
                Dismiss
              </button>
            </div>
          ))}
        </section>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          const form = e.currentTarget;
          const content = String(new FormData(form).get("content") ?? "").trim();
          if (content) run(() => apiFetch(`${base}/`, { method: "POST", body: { content } })).then(() => form.reset());
        }}
        className="flex gap-2"
      >
        <input name="content" aria-label="New memory" placeholder="Something your agent should remember" className="flex-1 rounded border border-zinc-300 px-3 py-2" />
        <button className="rounded bg-zinc-900 px-3 py-2 text-white">Add</button>
      </form>

      <ul className="flex flex-col gap-2" aria-label="Saved memories">
        {saved.length === 0 && <li className="text-sm text-zinc-500">Nothing saved yet.</li>}
        {saved.map((m) => (
          <li key={m.id} className="flex items-center gap-3 rounded border border-zinc-200 p-3 text-sm">
            {editing === m.id ? (
              <form
                className="flex flex-1 gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  const content = String(new FormData(e.currentTarget).get("content"));
                  run(() => apiFetch(`${base}/${m.id}/`, { method: "PATCH", body: { content } })).then(() => setEditing(null));
                }}
              >
                <input name="content" defaultValue={m.content} aria-label="Edit memory" className="flex-1 rounded border border-zinc-300 px-2 py-1" />
                <button className="underline">Save</button>
              </form>
            ) : (
              <>
                <span className="flex-1">{m.content}</span>
                <button onClick={() => setEditing(m.id)} className="underline">Edit</button>
                <button onClick={() => run(() => apiFetch(`${base}/${m.id}/`, { method: "DELETE" }))} className="underline">Delete</button>
              </>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
