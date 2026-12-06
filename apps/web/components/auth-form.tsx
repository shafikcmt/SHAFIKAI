"use client";

import Link from "next/link";
import { useState } from "react";

import { formatErrors } from "@/lib/client";

export type Field = { name: string; label: string; type?: string; autoComplete?: string };

export function AuthForm({
  title,
  fields,
  submitLabel,
  onSubmit,
  footer,
  initialMessage,
}: {
  title: string;
  fields: Field[];
  submitLabel: string;
  onSubmit: (values: Record<string, string>) => Promise<string | void>;
  footer?: { href: string; label: string };
  initialMessage?: string;
}) {
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(initialMessage ?? null);
  const [busy, setBusy] = useState(false);

  async function handle(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const values = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    setBusy(true);
    setError(null);
    try {
      const msg = await onSubmit(values);
      if (msg) setMessage(msg);
    } catch (err) {
      setError(formatErrors(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-sm flex-col justify-center gap-4 p-6">
      <h1 className="text-2xl font-semibold">{title}</h1>
      <form onSubmit={handle} className="flex flex-col gap-3">
        {fields.map((f) => (
          <label key={f.name} className="flex flex-col gap-1 text-sm">
            {f.label}
            <input
              name={f.name}
              type={f.type ?? "text"}
              autoComplete={f.autoComplete}
              required
              className="rounded-md border border-zinc-300 px-3 py-2"
            />
          </label>
        ))}
        {error && (
          <p role="alert" className="text-sm text-red-700">
            {error}
          </p>
        )}
        {message && (
          <p role="status" className="text-sm text-green-800">
            {message}
          </p>
        )}
        <button
          type="submit"
          disabled={busy}
          className="rounded-md bg-zinc-900 px-3 py-2 text-white disabled:opacity-50"
        >
          {busy ? "Please wait…" : submitLabel}
        </button>
      </form>
      {footer && (
        <Link href={footer.href} className="text-sm text-zinc-600 underline">
          {footer.label}
        </Link>
      )}
    </main>
  );
}
