"use client";

import { ApiError, createSkillsClient, type SampleReply } from "@shafik/api-client";
import { useState } from "react";

import { TextArea } from "@/components/skills/skills-manager";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Field, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";

const api = createSkillsClient();

export function SampleReplies({
  locale,
  workspaceId,
  canEdit,
  initial,
}: {
  locale: Locale;
  workspaceId: string;
  canEdit: boolean;
  initial: SampleReply[];
}) {
  const [samples, setSamples] = useState(initial);
  const [situation, setSituation] = useState("");
  const [reply, setReply] = useState("");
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
      <div>
        <CardTitle>{t(locale, "samplesTitle")}</CardTitle>
        <p className="mt-1 text-sm text-muted">{t(locale, "samplesIntro")}</p>
      </div>
      {error && <FormAlert>{error}</FormAlert>}
      {samples.length === 0 ? (
        <p className="text-sm text-muted">{t(locale, "samplesEmpty")}</p>
      ) : (
        <ul className="flex flex-col gap-2" aria-label={t(locale, "samplesTitle")}>
          {samples.map((s) => (
            <li key={s.id} className="rounded-lg border border-line bg-surface px-3 py-2.5 text-sm">
              <div className="flex items-start justify-between gap-2">
                <p className="font-medium text-fg-strong">{s.situation}</p>
                {canEdit && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() =>
                      guard(async () => {
                        await api.deleteSample(workspaceId, s.id);
                        setSamples((list) => list.filter((x) => x.id !== s.id));
                      })
                    }
                  >
                    {t(locale, "deleteKey")}
                  </Button>
                )}
              </div>
              <p className="mt-1 whitespace-pre-wrap text-fg-2">{s.reply}</p>
            </li>
          ))}
        </ul>
      )}
      {canEdit && (
        <form
          className="flex flex-col gap-3 border-t border-line pt-4"
          onSubmit={(e) => {
            e.preventDefault();
            guard(async () => {
              const saved = await api.addSample(workspaceId, { situation: situation.trim(), reply: reply.trim() });
              setSamples((list) => [saved, ...list]);
              setSituation("");
              setReply("");
            });
          }}
        >
          <Field
            label={t(locale, "sampleSituation")}
            name="sample-situation"
            maxLength={200}
            placeholder={t(locale, "sampleSituationPlaceholder")}
            value={situation}
            onChange={(e) => setSituation(e.target.value)}
          />
          <TextArea id="sample-reply" label={t(locale, "sampleReply")} rows={4} maxLength={2000} value={reply} onChange={setReply} />
          <Button type="submit" variant="outline" className="self-start" disabled={!situation.trim() || !reply.trim()}>
            {t(locale, "addSample")}
          </Button>
        </form>
      )}
      <p className="text-xs text-muted">{t(locale, "learnFromMail")}</p>
    </Card>
  );
}
