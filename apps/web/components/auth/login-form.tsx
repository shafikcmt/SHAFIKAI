"use client";

import { createClient } from "@shafik/api-client";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import { Field, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";

import { useSubmit } from "./use-submit";

export function LoginForm({ locale, next = "/app" }: { locale: Locale; next?: string }) {
  const router = useRouter();
  const { pending, fieldErrors, error, run } = useSubmit(t(locale, "genericError"));

  function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    run(async () => {
      const api = createClient();
      await api.ensureCsrf();
      await api.login({ email: String(form.get("email")), password: String(form.get("password")) });
      router.push(next);
      router.refresh();
    });
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
      {error && <FormAlert>{error}</FormAlert>}
      <Field label={t(locale, "email")} name="email" type="email" autoComplete="email" required error={fieldErrors.email} />
      <Field
        label={t(locale, "password")}
        name="password"
        type="password"
        autoComplete="current-password"
        required
        error={fieldErrors.password}
      />
      <div className="-mt-1 text-right text-sm">
        <Link href="/forgot-password" className="font-medium text-accent-soft hover:text-fg-strong">
          {t(locale, "forgotPassword")}
        </Link>
      </div>
      <Button type="submit" disabled={pending}>
        {pending ? t(locale, "working") : t(locale, "loginButton")}
      </Button>
    </form>
  );
}
