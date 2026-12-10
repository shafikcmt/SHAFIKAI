"use client";

import { createClient } from "@shafik/api-client";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Field, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";

import { useSubmit } from "./use-submit";

export function ForgotForm({ locale }: { locale: Locale }) {
  const [done, setDone] = useState<string | null>(null);
  const { pending, fieldErrors, error, run } = useSubmit(t(locale, "genericError"));

  function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    run(async () => {
      const api = createClient();
      await api.ensureCsrf();
      const res = await api.requestPasswordReset(String(form.get("email")));
      setDone(res.detail);
    });
  }

  if (done) return <FormAlert tone="success">{done}</FormAlert>;
  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
      {error && <FormAlert>{error}</FormAlert>}
      <Field label={t(locale, "email")} name="email" type="email" autoComplete="email" required error={fieldErrors.email} />
      <Button type="submit" disabled={pending}>
        {pending ? t(locale, "working") : t(locale, "sendLink")}
      </Button>
    </form>
  );
}
