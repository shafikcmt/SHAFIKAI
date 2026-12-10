"use client";

import { ApiError, createSkillsClient, type KnowledgeDocument } from "@shafik/api-client";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";

const api = createSkillsClient();

function size(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function KnowledgeBase({
  locale,
  workspaceId,
  canEdit,
  initial,
}: {
  locale: Locale;
  workspaceId: string;
  canEdit: boolean;
  initial: KnowledgeDocument[];
}) {
  const [docs, setDocs] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  async function guard(fn: () => Promise<void>) {
    setError(null);
    setBusy(true);
    try {
      await fn();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t(locale, "genericError"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="flex flex-col gap-4">
      <div>
        <CardTitle>{t(locale, "knowledgeTitle")}</CardTitle>
        <p className="mt-1 text-sm text-muted">{t(locale, "knowledgeIntro")}</p>
      </div>
      {error && <FormAlert>{error}</FormAlert>}
      {canEdit && (
        <div className="flex flex-col gap-1.5">
          <label htmlFor="knowledge-file" className="sr-only">
            {t(locale, "uploadFile")}
          </label>
          <input
            ref={input}
            id="knowledge-file"
            type="file"
            accept=".pdf,.docx,.xlsx,.txt,.md"
            className="sr-only"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (!file) return;
              guard(async () => {
                const doc = await api.uploadDocument(workspaceId, file);
                setDocs((list) => [doc, ...list]);
              }).finally(() => {
                if (input.current) input.current.value = "";
              });
            }}
          />
          <Button variant="outline" disabled={busy} onClick={() => input.current?.click()} className="self-start">
            {busy ? t(locale, "uploading") : t(locale, "uploadFile")}
          </Button>
          <p className="text-xs text-muted">{t(locale, "uploadHint")}</p>
        </div>
      )}
      {docs.length === 0 ? (
        <p className="text-sm text-muted">{t(locale, "knowledgeEmpty")}</p>
      ) : (
        <ul className="flex flex-col divide-y divide-line rounded-lg border border-line" aria-label={t(locale, "knowledgeTitle")}>
          {docs.map((d) => (
            <li key={d.id} className="flex items-center gap-3 px-3 py-2.5 text-sm">
              <span className="w-12 shrink-0 rounded bg-raised px-1.5 py-0.5 text-center font-mono text-[11px] uppercase text-accent-soft">
                {d.kind}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-fg">{d.title}</span>
                <span className="text-xs text-muted">
                  {size(d.size_bytes)} · {t(locale, "parts")}: {d.chunk_count}
                </span>
              </span>
              {canEdit && (
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={busy}
                  onClick={() =>
                    guard(async () => {
                      await api.deleteDocument(workspaceId, d.id);
                      setDocs((list) => list.filter((x) => x.id !== d.id));
                    })
                  }
                >
                  {t(locale, "deleteKey")}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
