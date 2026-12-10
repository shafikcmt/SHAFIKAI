"use client";

import {
  ApiError,
  createSkillsClient,
  SKILL_TOOLS,
  type Skill,
  type SkillInput,
  type SkillTemplate,
  type TestRunResult,
} from "@shafik/api-client";
import { useState } from "react";

import { ToolSteps } from "@/components/agent/tool-steps";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { controlClass, Field, FormAlert } from "@/components/ui/field";
import { t, type Locale, type MessageKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const api = createSkillsClient();

type Draft = {
  id?: string;
  name: string;
  description: string;
  triggers: string;
  steps: string;
  allowed_tools: string[];
  enabled: boolean;
  schedule_hour: number | null;
};

const empty: Draft = {
  name: "",
  description: "",
  triggers: "",
  steps: "",
  allowed_tools: ["search_notes"],
  enabled: true,
  schedule_hour: null,
};

function toDraft(s: Skill): Draft {
  return {
    id: s.id,
    name: s.name,
    description: s.description,
    triggers: s.triggers.join("\n"),
    steps: s.steps,
    allowed_tools: s.allowed_tools,
    enabled: s.enabled,
    schedule_hour: s.schedule_hour,
  };
}

function toInput(d: Draft): SkillInput {
  return {
    name: d.name.trim(),
    description: d.description.trim(),
    triggers: d.triggers
      .split("\n")
      .map((x) => x.trim())
      .filter(Boolean),
    steps: d.steps.trim(),
    allowed_tools: d.allowed_tools,
    enabled: d.enabled,
    schedule_hour: d.schedule_hour,
  };
}

const toolLabel = (locale: Locale, name: string) => t(locale, `tool_${name}` as MessageKey);

export function SkillsManager({
  locale,
  workspaceId,
  canEdit,
  initial,
  templates,
}: {
  locale: Locale;
  workspaceId: string;
  canEdit: boolean;
  initial: Skill[];
  templates: SkillTemplate[];
}) {
  const [skills, setSkills] = useState(initial);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [testing, setTesting] = useState<{ id: string; input: string; result?: TestRunResult } | null>(null);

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

  function upsert(skill: Skill) {
    setSkills((list) => {
      const rest = list.filter((s) => s.id !== skill.id);
      return [...rest, skill].sort((a, b) => a.name.localeCompare(b.name));
    });
  }

  return (
    <Card className="flex flex-col gap-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-xl">
          <CardTitle>{t(locale, "skillsTitle")}</CardTitle>
          <p className="mt-1 text-sm text-muted">{t(locale, "skillsIntro")}</p>
        </div>
        {canEdit && !draft && (
          <Button onClick={() => setDraft({ ...empty })}>{t(locale, "newSkill")}</Button>
        )}
      </div>
      {error && <FormAlert>{error}</FormAlert>}

      {draft && (
        <form
          aria-label={t(locale, "newSkill")}
          className="flex flex-col gap-4 rounded-xl border border-line bg-surface-2/50 p-4"
          onSubmit={(e) => {
            e.preventDefault();
            guard(async () => {
              const input = toInput(draft);
              const saved = draft.id
                ? await api.updateSkill(workspaceId, draft.id, input)
                : await api.createSkill(workspaceId, input);
              upsert(saved);
              setDraft(null);
            });
          }}
        >
          <div className="grid gap-4 md:grid-cols-2">
            <Field
              label={t(locale, "skillName")}
              name="skill-name"
              required
              maxLength={60}
              value={draft.name}
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
            />
            <Field
              label={t(locale, "skillDescription")}
              name="skill-description"
              maxLength={200}
              value={draft.description}
              onChange={(e) => setDraft({ ...draft, description: e.target.value })}
            />
          </div>
          <TextArea
            id="skill-triggers"
            label={t(locale, "skillTriggers")}
            hint={t(locale, "skillTriggersHint")}
            rows={3}
            value={draft.triggers}
            onChange={(v) => setDraft({ ...draft, triggers: v })}
          />
          <TextArea
            id="skill-steps"
            label={t(locale, "skillSteps")}
            hint={t(locale, "skillStepsHint")}
            rows={6}
            maxLength={4000}
            required
            value={draft.steps}
            onChange={(v) => setDraft({ ...draft, steps: v })}
          />
          <fieldset className="flex flex-col gap-2">
            <legend className="text-sm font-medium text-fg">{t(locale, "skillTools")}</legend>
            <p className="text-xs text-muted">{t(locale, "skillToolsHint")}</p>
            <div className="mt-1 grid gap-2 sm:grid-cols-2">
              {SKILL_TOOLS.map((tool) => {
                const checked = draft.allowed_tools.includes(tool.name);
                return (
                  <label
                    key={tool.name}
                    className={cn(
                      "flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm",
                      checked ? "border-accent/60 bg-raised text-fg-strong" : "border-line text-fg-2",
                    )}
                  >
                    <input
                      type="checkbox"
                      className="h-4 w-4 accent-[var(--color-accent)]"
                      checked={checked}
                      onChange={() =>
                        setDraft({
                          ...draft,
                          allowed_tools: checked
                            ? draft.allowed_tools.filter((x) => x !== tool.name)
                            : [...draft.allowed_tools, tool.name],
                        })
                      }
                    />
                    <span className="flex-1">{toolLabel(locale, tool.name)}</span>
                    <RiskChip risk={tool.risk} />
                  </label>
                );
              })}
            </div>
          </fieldset>
          <div className="flex flex-wrap items-end gap-4">
            <label className="flex items-center gap-2 text-sm text-fg">
              <input
                type="checkbox"
                className="h-4 w-4 accent-[var(--color-accent)]"
                checked={draft.schedule_hour !== null}
                onChange={(e) => setDraft({ ...draft, schedule_hour: e.target.checked ? 8 : null })}
              />
              {t(locale, "skillSchedule")}
            </label>
            {draft.schedule_hour !== null && (
              <div className="flex flex-col gap-1">
                <label htmlFor="skill-hour" className="text-xs text-muted">
                  {t(locale, "digestHour")}
                </label>
                <select
                  id="skill-hour"
                  value={draft.schedule_hour}
                  onChange={(e) => setDraft({ ...draft, schedule_hour: Number(e.target.value) })}
                  className={cn(controlClass, "h-9 px-2 text-sm")}
                >
                  {Array.from({ length: 24 }, (_, h) => (
                    <option key={h} value={h}>
                      {String(h).padStart(2, "0")}:00
                    </option>
                  ))}
                </select>
              </div>
            )}
            <label className="flex items-center gap-2 text-sm text-fg">
              <input
                type="checkbox"
                className="h-4 w-4 accent-[var(--color-accent)]"
                checked={draft.enabled}
                onChange={(e) => setDraft({ ...draft, enabled: e.target.checked })}
              />
              {t(locale, "skillEnabled")}
            </label>
          </div>
          <p className="text-xs text-muted">{t(locale, "skillScheduleHint")}</p>
          <div className="flex gap-2">
            <Button type="submit" disabled={busy || !draft.name.trim() || !draft.steps.trim()}>
              {busy ? t(locale, "working") : t(locale, "save")}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setDraft(null)}>
              {t(locale, "cancel")}
            </Button>
          </div>
        </form>
      )}

      {skills.length === 0 ? (
        <p className="text-sm text-muted">{t(locale, "skillsEmpty")}</p>
      ) : (
        <ul className="flex flex-col gap-3" aria-label={t(locale, "skillsTitle")}>
          {skills.map((s) => (
            <li key={s.id} className="rounded-xl border border-line bg-surface p-4">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-display text-base font-semibold text-fg-strong">{s.name}</h3>
                    <Badge tone={s.enabled ? "ok" : "neutral"}>
                      {s.enabled ? t(locale, "skillEnabled") : t(locale, "skillOff")}
                    </Badge>
                    {s.schedule_hour !== null && (
                      <Badge>
                        {t(locale, "daily")} {String(s.schedule_hour).padStart(2, "0")}:00
                      </Badge>
                    )}
                  </div>
                  {s.description && <p className="mt-1 text-sm text-fg-2">{s.description}</p>}
                  {s.triggers.length > 0 && (
                    <p className="mt-2 flex flex-wrap gap-1.5">
                      {s.triggers.map((tr) => (
                        <span key={tr} className="rounded-md bg-raised px-2 py-0.5 text-xs text-accent-soft">
                          “{tr}”
                        </span>
                      ))}
                    </p>
                  )}
                  <p className="mt-2 text-xs text-muted">
                    {s.allowed_tools.map((x) => toolLabel(locale, x)).join(" · ") || "—"}
                  </p>
                </div>
                {canEdit && (
                  <div className="flex shrink-0 flex-wrap gap-1">
                    <Button size="sm" variant="outline" onClick={() => setTesting({ id: s.id, input: "" })}>
                      {t(locale, "testRun")}
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setDraft(toDraft(s))}>
                      {t(locale, "edit")}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() =>
                        guard(async () => {
                          await api.deleteSkill(workspaceId, s.id);
                          setSkills((list) => list.filter((x) => x.id !== s.id));
                        })
                      }
                    >
                      {t(locale, "deleteKey")}
                    </Button>
                  </div>
                )}
              </div>
              {testing?.id === s.id && (
                <div className="mt-4 flex flex-col gap-3 border-t border-line pt-4">
                  <p className="text-xs text-muted">{t(locale, "testRunIntro")}</p>
                  <form
                    className="flex flex-col gap-2 sm:flex-row"
                    onSubmit={(e) => {
                      e.preventDefault();
                      guard(async () => {
                        const result = await api.testRun(workspaceId, s.id, testing.input);
                        setTesting({ ...testing, result });
                      });
                    }}
                  >
                    <label htmlFor={`test-${s.id}`} className="sr-only">
                      {t(locale, "testInput")}
                    </label>
                    <input
                      id={`test-${s.id}`}
                      value={testing.input}
                      maxLength={2000}
                      placeholder={t(locale, "testInput")}
                      onChange={(e) => setTesting({ ...testing, input: e.target.value })}
                      className={cn(controlClass, "h-11 min-w-0 flex-1 px-3 text-base")}
                    />
                    <Button type="submit" disabled={busy}>
                      {busy ? t(locale, "working") : t(locale, "runTest")}
                    </Button>
                  </form>
                  {testing.result && (
                    <section aria-label={t(locale, "testResult")} className="rounded-lg bg-surface-2 p-3">
                      <ToolSteps locale={locale} workspaceId={workspaceId} steps={testing.result.log} />
                      <p className="whitespace-pre-wrap text-sm text-fg">{testing.result.reply}</p>
                    </section>
                  )}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}

      {canEdit && templates.length > 0 && (
        <section className="flex flex-col gap-3 border-t border-line pt-5">
          <h3 className="font-display text-sm font-semibold uppercase tracking-wide text-fg-2">
            {t(locale, "templatesTitle")}
          </h3>
          <ul className="grid gap-3 md:grid-cols-3">
            {templates.map((tpl) => (
              <li key={tpl.id} className="flex flex-col gap-2 rounded-xl border border-line bg-surface-2/50 p-4">
                <p className="font-medium text-fg-strong">{tpl.name}</p>
                <p className="flex-1 text-sm text-muted">{tpl.description}</p>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() =>
                    guard(async () => {
                      upsert(await api.copyTemplate(workspaceId, tpl.id));
                    })
                  }
                >
                  {t(locale, "useTemplate")}
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </Card>
  );
}

function RiskChip({ risk }: { risk: string }) {
  return (
    <span
      className={cn(
        "rounded px-1.5 py-0.5 font-mono text-[11px] uppercase",
        risk === "read" ? "bg-surface-2 text-accent-soft" : "bg-surface-2 text-violet",
      )}
    >
      {risk}
    </span>
  );
}

export function TextArea({
  id,
  label,
  hint,
  value,
  onChange,
  rows = 4,
  maxLength,
  required,
  placeholder,
}: {
  id: string;
  label: string;
  hint?: string;
  value: string;
  onChange: (value: string) => void;
  rows?: number;
  maxLength?: number;
  required?: boolean;
  placeholder?: string;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium text-fg">
        {label}
      </label>
      <textarea
        id={id}
        rows={rows}
        value={value}
        maxLength={maxLength}
        required={required}
        placeholder={placeholder}
        aria-describedby={hint ? `${id}-hint` : undefined}
        onChange={(e) => onChange(e.target.value)}
        className={cn(controlClass, "px-3 py-2 text-base")}
      />
      {hint && (
        <p id={`${id}-hint`} className="text-xs text-muted">
          {hint}
        </p>
      )}
    </div>
  );
}
