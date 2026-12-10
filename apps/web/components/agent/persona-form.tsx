"use client";

import { ApiError, createAgentClient, type Persona } from "@shafik/api-client";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { controlClass, Field, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const api = createAgentClient();

function Select({ id, label, value, options }: { id: string; label: string; value: string; options: [string, string][] }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium text-fg">
        {label}
      </label>
      <select id={id} name={id} defaultValue={value} className={cn(controlClass, "h-11 px-3 text-base")}>
        {options.map(([v, l]) => (
          <option key={v} value={v}>
            {l}
          </option>
        ))}
      </select>
    </div>
  );
}

export function PersonaForm({ locale, workspaceId, persona }: { locale: Locale; workspaceId: string; persona: Persona }) {
  const router = useRouter();
  const [state, setState] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState(persona.name);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setState("saving");
    setError(null);
    try {
      await api.updatePersona(workspaceId, {
        name: String(f.get("name") ?? ""),
        personality: f.get("personality") as Persona["personality"],
        language: f.get("language") as Persona["language"],
        instructions: String(f.get("instructions") ?? ""),
      });
      setState("saved");
      router.refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t(locale, "genericError"));
      setState("idle");
    }
  }

  return (
    <Card className="flex flex-col gap-5">
      <div className="flex items-center gap-4">
        <div
          aria-hidden
          className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full border border-accent/60 bg-raised font-display text-xl font-bold text-accent"
        >
          {(name || "?").charAt(0).toUpperCase()}
        </div>
        <div>
          <CardTitle>{t(locale, "personaTitle")}</CardTitle>
          <p className="mt-1 text-sm text-muted">{t(locale, "personaIntro")}</p>
        </div>
      </div>
      <form onSubmit={onSubmit} className="flex flex-col gap-4">
        {error && <FormAlert>{error}</FormAlert>}
        {state === "saved" && <FormAlert tone="success">{t(locale, "saved")}</FormAlert>}
        <Field
          label={t(locale, "paName")}
          name="name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={24}
          required
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <Select
            id="personality"
            label={t(locale, "personality")}
            value={persona.personality}
            options={(["friendly", "professional", "concise"] as const).map((p) => [p, t(locale, `personality_${p}`)])}
          />
          <Select
            id="language"
            label={t(locale, "replyLanguage")}
            value={persona.language}
            options={(["auto", "en", "bn"] as const).map((l) => [l, t(locale, `lang_${l}`)])}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="instructions" className="text-sm font-medium text-fg">
            {t(locale, "instructions")}
          </label>
          <textarea
            id="instructions"
            name="instructions"
            defaultValue={persona.instructions}
            maxLength={1000}
            rows={3}
            aria-describedby="instructions-hint"
            className={cn(controlClass, "px-3 py-2 text-base")}
          />
          <p id="instructions-hint" className="text-xs text-muted">
            {t(locale, "instructionsHint")}
          </p>
        </div>
        <div>
          <Button type="submit" disabled={state === "saving"}>
            {state === "saving" ? t(locale, "working") : t(locale, "save")}
          </Button>
        </div>
      </form>
    </Card>
  );
}
