"use client";

import { ApiError, createAgentClient, type Persona, type PersonaVoice } from "@shafik/api-client";
import { useRouter } from "next/navigation";
import { useState, useSyncExternalStore } from "react";

import { Button } from "@/components/ui/button";
import { speak } from "@/components/chat/voice-input";
import { Card, CardTitle } from "@/components/ui/card";
import { controlClass, Field, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const api = createAgentClient();

/** Common zones for our users; the saved zone and the device's zone are added if missing. */
const ZONES = [
  "Asia/Dhaka",
  "Asia/Kolkata",
  "Asia/Dubai",
  "Asia/Riyadh",
  "Asia/Kuala_Lumpur",
  "Asia/Singapore",
  "Europe/London",
  "America/New_York",
  "UTC",
];

const noop = () => () => {};

function deviceZone(): string | null {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone ?? null;
  } catch {
    return null;
  }
}

function Select({
  id,
  label,
  value,
  options,
  onChange,
  hint,
}: {
  id: string;
  label: string;
  value: string;
  options: [string, string][];
  onChange?: (value: string) => void;
  hint?: string;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium text-fg">
        {label}
      </label>
      <select
        id={id}
        name={id}
        defaultValue={value}
        onChange={onChange ? (e) => onChange(e.target.value) : undefined}
        aria-describedby={hint ? `${id}-hint` : undefined}
        className={cn(controlClass, "h-11 px-3 text-base")}
      >
        {options.map(([v, l]) => (
          <option key={v} value={v}>
            {l}
          </option>
        ))}
      </select>
      {hint && (
        <p id={`${id}-hint`} className="text-xs text-muted">
          {hint}
        </p>
      )}
    </div>
  );
}

export function PersonaForm({ locale, workspaceId, persona }: { locale: Locale; workspaceId: string; persona: Persona }) {
  const router = useRouter();
  const [state, setState] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState(persona.name);
  const [voice, setVoice] = useState<PersonaVoice>(persona.voice);
  // Read on the client only, so the server render and hydration agree.
  const device = useSyncExternalStore(noop, deviceZone, () => null);
  const zones = [...new Set([persona.time_zone, ...(device ? [device] : []), ...ZONES])];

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
        voice: f.get("voice") as PersonaVoice,
        time_zone: String(f.get("time_zone") ?? persona.time_zone),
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
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="flex flex-col gap-2">
            <Select
              id="voice"
              label={t(locale, "voiceStyle")}
              value={persona.voice}
              onChange={(v) => setVoice(v as PersonaVoice)}
              options={(["default", "calm", "bright"] as const).map((v) => [v, t(locale, `voice_${v}`)])}
            />
            <div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => speak(t(locale, "voicePreviewText").replace("{name}", name || persona.name), voice)}
              >
                {t(locale, "previewVoice")}
              </Button>
            </div>
          </div>
          <Select
            id="time_zone"
            label={t(locale, "timeZone")}
            value={persona.time_zone}
            hint={t(locale, "timeZoneHint")}
            options={zones.map((z) => [
              z,
              `${z.replace(/_/g, " ")}${z === device ? ` (${t(locale, "deviceZone")})` : ""}`,
            ])}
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
