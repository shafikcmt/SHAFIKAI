"use client";

import { ApiError, createAgentClient, type MemoryItem } from "@shafik/api-client";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { controlClass, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const api = createAgentClient();

export function MemoryList({
  locale,
  workspaceId,
  initial,
  canEdit,
}: {
  locale: Locale;
  workspaceId: string;
  initial: MemoryItem[];
  canEdit: boolean;
}) {
  const [items, setItems] = useState(initial);
  const [draft, setDraft] = useState("");
  const [editing, setEditing] = useState<{ id: string; text: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function guard(fn: () => Promise<void>) {
    setError(null);
    try {
      await fn();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t(locale, "genericError"));
    }
  }

  return (
    <Card className="flex flex-col gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <CardTitle>{t(locale, "memoryTitle")}</CardTitle>
          <p className="mt-1 text-sm text-muted">{t(locale, "memoryIntro")}</p>
        </div>
        <a
          href={api.memoryExportUrl(workspaceId)}
          className="rounded-lg border border-line-strong bg-surface-2 px-3 py-2 text-sm text-fg hover:bg-raised"
        >
          {t(locale, "exportMemory")}
        </a>
      </div>
      {error && <FormAlert>{error}</FormAlert>}
      {items.length === 0 ? (
        <p className="text-sm text-muted">{t(locale, "memoryEmpty")}</p>
      ) : (
        <ul className="flex flex-col divide-y divide-line rounded-lg border border-line">
          {items.map((m) => (
            <li key={m.id} className="flex flex-wrap items-center gap-2 px-3 py-2.5 text-sm">
              {editing?.id === m.id ? (
                <form
                  className="flex w-full gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    guard(async () => {
                      const saved = await api.updateMemory(workspaceId, m.id, editing.text);
                      setItems((list) => list.map((x) => (x.id === m.id ? saved : x)));
                      setEditing(null);
                    });
                  }}
                >
                  <label htmlFor={`mem-${m.id}`} className="sr-only">
                    {t(locale, "edit")}
                  </label>
                  <input
                    id={`mem-${m.id}`}
                    value={editing.text}
                    maxLength={500}
                    onChange={(e) => setEditing({ id: m.id, text: e.target.value })}
                    className={cn(controlClass, "h-9 min-w-0 flex-1 px-3 text-sm")}
                  />
                  <Button size="sm" type="submit">
                    {t(locale, "save")}
                  </Button>
                  <Button size="sm" variant="ghost" type="button" onClick={() => setEditing(null)}>
                    {t(locale, "cancel")}
                  </Button>
                </form>
              ) : (
                <>
                  <span className="min-w-0 flex-1 text-fg">{m.content}</span>
                  {canEdit && (
                    <span className="flex gap-1">
                      <Button size="sm" variant="ghost" onClick={() => setEditing({ id: m.id, text: m.content })}>
                        {t(locale, "edit")}
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() =>
                          guard(async () => {
                            await api.deleteMemory(workspaceId, m.id);
                            setItems((list) => list.filter((x) => x.id !== m.id));
                          })
                        }
                      >
                        {t(locale, "deleteKey")}
                      </Button>
                    </span>
                  )}
                </>
              )}
            </li>
          ))}
        </ul>
      )}
      {canEdit && (
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            const text = draft.trim();
            if (!text) return;
            guard(async () => {
              const saved = await api.addMemory(workspaceId, text);
              setItems((list) => [saved, ...list]);
              setDraft("");
            });
          }}
        >
          <label htmlFor="new-memory" className="sr-only">
            {t(locale, "memoryPlaceholder")}
          </label>
          <input
            id="new-memory"
            value={draft}
            maxLength={500}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={t(locale, "memoryPlaceholder")}
            className={cn(controlClass, "h-11 min-w-0 flex-1 px-3 text-base")}
          />
          <Button type="submit" variant="outline" disabled={!draft.trim()}>
            {t(locale, "addMemory")}
          </Button>
        </form>
      )}
    </Card>
  );
}
