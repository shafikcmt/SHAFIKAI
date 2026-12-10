"use client";

import { createClient, type Me } from "@shafik/api-client";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useSubmit } from "@/components/auth/use-submit";
import { setLocaleCookie } from "@/components/language-toggle";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { controlClass, Field, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export function SettingsForm({ locale, me }: { locale: Locale; me: Me }) {
  const router = useRouter();
  const workspace = me.workspaces[0];
  const canRename = workspace?.role === "owner" || workspace?.role === "admin";
  const [saved, setSaved] = useState(false);
  const { pending, fieldErrors, error, run } = useSubmit(t(locale, "genericError"));

  function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setSaved(false);
    run(async () => {
      const api = createClient();
      const language = form.get("language") === "bn" ? "bn" : "en";
      await api.updateMe({ name: String(form.get("name")), language });
      const wsName = String(form.get("workspace") ?? "");
      if (workspace && canRename && wsName && wsName !== workspace.name) {
        await api.renameWorkspace(workspace.id, wsName);
      }
      setLocaleCookie(language);
      setSaved(true);
      router.refresh();
    });
  }

  return (
    <form onSubmit={onSubmit} className="flex max-w-xl flex-col gap-6" noValidate>
      {error && <FormAlert>{error}</FormAlert>}
      {saved && <FormAlert tone="success">{t(locale, "saved")}</FormAlert>}
      <Card className="flex flex-col gap-4">
        <CardTitle>{t(locale, "profile")}</CardTitle>
        <Field label={t(locale, "name")} name="name" defaultValue={me.user.name} required error={fieldErrors.name} />
        <Field label={t(locale, "email")} name="email" defaultValue={me.user.email} disabled />
        <div className="flex flex-col gap-1.5">
          <label htmlFor="language" className="text-sm font-medium text-fg">
            {t(locale, "language")}
          </label>
          <select
            id="language"
            name="language"
            defaultValue={me.user.language}
            className={cn(controlClass, "h-11 px-3 text-base")}
          >
            <option value="en">English</option>
            <option value="bn">বাংলা</option>
          </select>
        </div>
      </Card>
      {workspace && (
        <Card className="flex flex-col gap-4">
          <CardTitle>{t(locale, "workspace")}</CardTitle>
          <Field
            label={t(locale, "workspaceName")}
            name="workspace"
            defaultValue={workspace.name}
            disabled={!canRename}
            hint={canRename ? undefined : t(locale, "onlyOwners")}
          />
        </Card>
      )}
      <div>
        <Button type="submit" disabled={pending}>
          {pending ? t(locale, "working") : t(locale, "save")}
        </Button>
      </div>
    </form>
  );
}
