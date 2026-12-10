"use client";

import { createClient } from "@shafik/api-client";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Field, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";

import { useSubmit } from "./use-submit";

export function ResetForm({ locale, uid, token }: { locale: Locale; uid?: string; token?: string }) {
  const [done, setDone] = useState<string | null>(null);
  const { pending, fieldErrors, error, run } = useSubmit(t(locale, "genericError"));

  if (!uid || !token) return <FormAlert>{t(locale, "invalidLink")}</FormAlert>;

  function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    run(async () => {
      const api = createClient();
      await api.ensureCsrf();
      const res = await api.confirmPasswordReset({ uid: uid!, token: token!, new_password: String(form.get("new_password")) });
      setDone(res.detail);
    });
  }

  if (done)
    return (
      <div className="flex flex-col gap-4">
        <FormAlert tone="success">{done}</FormAlert>
        <Link href="/login" className="font-semibold text-accent-soft">
          {t(locale, "loginButton")}
        </Link>
      </div>
    );
  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
      {error && <FormAlert>{error}</FormAlert>}
      <Field
        label={t(locale, "newPassword")}
        name="new_password"
        type="password"
        autoComplete="new-password"
        required
        hint={t(locale, "passwordHint")}
        error={fieldErrors.new_password}
      />
      <Button type="submit" disabled={pending}>
        {pending ? t(locale, "working") : t(locale, "savePassword")}
      </Button>
    </form>
  );
}
