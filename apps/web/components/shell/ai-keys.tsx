"use client";

import { ApiError, createChatClient, type Credential, type Vendor } from "@shafik/api-client";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Field, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";

const VENDORS: { value: Vendor; label: string }[] = [
  { value: "openai", label: "OpenAI" },
  { value: "anthropic", label: "Anthropic" },
  { value: "gemini", label: "Google Gemini" },
];

const api = createChatClient();

export function AiKeys({
  locale,
  workspaceId,
  canManage,
  initial,
}: {
  locale: Locale;
  workspaceId: string;
  canManage: boolean;
  initial: Credential[];
}) {
  const [keys, setKeys] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function guard(fn: () => Promise<void>) {
    setError(null);
    setNotice(null);
    setPending(true);
    try {
      await fn();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t(locale, "genericError"));
    } finally {
      setPending(false);
    }
  }

  function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const data = new FormData(form);
    guard(async () => {
      const saved = await api.saveCredential(workspaceId, {
        vendor: data.get("vendor") as Vendor,
        api_key: String(data.get("api_key") ?? ""),
      });
      setKeys((list) => [...list.filter((k) => k.vendor !== saved.vendor), saved]);
      form.reset();
      setNotice(t(locale, "saved"));
    });
  }

  return (
    <Card className="flex max-w-xl flex-col gap-4">
      <CardTitle>{t(locale, "aiKeysTitle")}</CardTitle>
      <p className="text-sm text-slate-600">{t(locale, "aiKeysIntro")}</p>
      {error && <FormAlert>{error}</FormAlert>}
      {notice && <FormAlert tone="success">{notice}</FormAlert>}
      {keys.length === 0 ? (
        <p className="text-sm text-slate-500">{t(locale, "noKeys")}</p>
      ) : (
        <ul className="flex flex-col divide-y divide-slate-100 rounded-lg border border-slate-200">
          {keys.map((k) => (
            <li key={k.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
              <span>
                <strong className="font-semibold">{VENDORS.find((v) => v.value === k.vendor)?.label ?? k.vendor}</strong>{" "}
                <span className="text-slate-500">
                  {t(locale, "keyEndsWith")} …{k.last4}
                </span>
                {k.last_test_ok === true && <span className="ml-2 text-green-700">{t(locale, "keyOk")}</span>}
                {k.last_test_ok === false && <span className="ml-2 text-red-700">{t(locale, "keyFailed")}</span>}
              </span>
              {canManage && (
                <span className="flex gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={pending}
                    onClick={() =>
                      guard(async () => {
                        const res = await api.testCredential(workspaceId, k.id);
                        setKeys((list) => list.map((x) => (x.id === k.id ? { ...x, last_test_ok: res.ok } : x)));
                        if (res.ok) setNotice(res.message);
                        else setError(res.message);
                      })
                    }
                  >
                    {t(locale, "testKey")}
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={pending}
                    onClick={() =>
                      guard(async () => {
                        await api.deleteCredential(workspaceId, k.id);
                        setKeys((list) => list.filter((x) => x.id !== k.id));
                      })
                    }
                  >
                    {t(locale, "deleteKey")}
                  </Button>
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {canManage ? (
        <form onSubmit={onSubmit} className="flex flex-col gap-3" autoComplete="off">
          <div className="flex flex-col gap-1.5">
            <label htmlFor="vendor" className="text-sm font-medium text-slate-800">
              {t(locale, "provider")}
            </label>
            <select id="vendor" name="vendor" className="h-11 rounded-lg border border-slate-300 bg-white px-3 text-base">
              {VENDORS.map((v) => (
                <option key={v.value} value={v.value}>
                  {v.label}
                </option>
              ))}
            </select>
          </div>
          <Field label={t(locale, "apiKey")} name="api_key" type="password" autoComplete="off" required minLength={8} />
          <div>
            <Button type="submit" disabled={pending}>
              {t(locale, "addKey")}
            </Button>
          </div>
        </form>
      ) : (
        <p className="text-sm text-slate-500">{t(locale, "onlyOwnersKeys")}</p>
      )}
    </Card>
  );
}
