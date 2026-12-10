"use client";

import { createClient } from "@shafik/api-client";
import { useRouter } from "next/navigation";

import { setLocaleCookie } from "@/components/language-toggle";
import { Button } from "@/components/ui/button";
import { Field, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";

import { useSubmit } from "./use-submit";

export function SignupForm({ locale }: { locale: Locale }) {
  const router = useRouter();
  const { pending, fieldErrors, error, run } = useSubmit(t(locale, "genericError"));

  function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    run(async () => {
      const api = createClient();
      await api.ensureCsrf();
      await api.signup({
        name: String(form.get("name")),
        email: String(form.get("email")),
        password: String(form.get("password")),
      });
      if (locale !== "en") {
        await api.updateMe({ language: locale });
      }
      setLocaleCookie(locale);
      router.push("/app");
      router.refresh();
    });
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
      {error && <FormAlert>{error}</FormAlert>}
      <Field label={t(locale, "name")} name="name" autoComplete="name" required error={fieldErrors.name} />
      <Field label={t(locale, "email")} name="email" type="email" autoComplete="email" required error={fieldErrors.email} />
      <Field
        label={t(locale, "password")}
        name="password"
        type="password"
        autoComplete="new-password"
        required
        hint={t(locale, "passwordHint")}
        error={fieldErrors.password ?? fieldErrors.non_field_errors}
      />
      <Button type="submit" disabled={pending}>
        {pending ? t(locale, "working") : t(locale, "signupButton")}
      </Button>
    </form>
  );
}
