"use client";

import { ApiError, createBillingClient, formatMoney, type BillingOverview, type PlanInfo } from "@shafik/api-client";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { FormAlert } from "@/components/ui/field";
import { t, type Locale, type MessageKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const api = createBillingClient();

function Limits({ locale, plan }: { locale: Locale; plan: PlanInfo }) {
  const fmt = (n: number) => n.toLocaleString(locale === "bn" ? "bn-BD" : "en-US");
  const rows: [MessageKey, number][] = [
    ["limitTokensMonth", plan.monthly_token_limit],
    ["limitSkills", plan.max_skills],
    ["limitDocuments", plan.max_documents],
    ["limitMailboxes", plan.max_mailboxes],
    ["limitDevices", plan.max_devices],
    ["limitVoice", plan.monthly_voice_minutes],
    ["limitDrafts", plan.monthly_ai_drafts],
    ["limitSummaries", plan.monthly_mail_summaries],
  ];
  return (
    <dl className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-2 text-sm">
      {rows.map(([key, value]) => (
        <div key={key} className="contents">
          <dt className="text-muted">{t(locale, key)}</dt>
          <dd className="text-right font-medium text-fg-strong tabular-nums">{fmt(value)}</dd>
        </div>
      ))}
    </dl>
  );
}

export function BillingPanel({
  locale,
  workspaceId,
  overview,
  outcome,
}: {
  locale: Locale;
  workspaceId: string;
  overview: BillingOverview;
  outcome: "success" | "failed" | "canceled" | "pending" | null;
}) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const { plan, subscription, plans, payments, mode, can_manage } = overview;
  const payable = mode === "sandbox" && can_manage;

  async function pay(priceId: string) {
    setError(null);
    setBusy(priceId);
    try {
      const { url } = await api.checkout(workspaceId, priceId);
      window.location.assign(url);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t(locale, "genericError"));
      setBusy(null);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      {outcome && (
        <FormAlert tone={outcome === "success" ? "success" : "error"}>{t(locale, `payment_${outcome}`)}</FormAlert>
      )}
      {mode === "sandbox" && (
        <p className="rounded-lg border border-accent/40 bg-raised px-3 py-2 text-sm text-accent-soft">
          {t(locale, "sandboxBanner")}
        </p>
      )}
      {error && <FormAlert>{error}</FormAlert>}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <Card className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle>{t(locale, "currentPlan")}</CardTitle>
            {subscription && (
              <Badge tone={subscription.status === "active" || subscription.status === "trial" ? "ok" : "error"}>
                {t(locale, `planStatus_${subscription.status}`)}
              </Badge>
            )}
          </div>
          <p className="font-display text-3xl font-semibold text-fg-strong" data-testid="current-plan">
            {plan?.name ?? "—"}
          </p>
          {subscription?.current_period_end ? (
            <p className="text-sm text-fg-2">
              {t(locale, "renewsOn")}:{" "}
              {new Date(subscription.current_period_end).toLocaleDateString(locale === "bn" ? "bn-BD" : "en-GB")}
            </p>
          ) : (
            <p className="text-sm text-muted">{t(locale, "freePlanNote")}</p>
          )}
          {subscription?.status === "past_due" && <p className="text-sm text-danger">{t(locale, "pastDueHint")}</p>}
          {plan && <Limits locale={locale} plan={plan} />}
          {overview.credits > 0 && (
            <p className="text-sm text-fg-2">
              {t(locale, "credits")}: <span className="font-medium text-fg-strong">{overview.credits}</span>
            </p>
          )}
        </Card>

        <Card className="flex flex-col gap-4">
          <CardTitle>{t(locale, "plansTitle")}</CardTitle>
          {!can_manage && <p className="text-sm text-muted">{t(locale, "ownerOnly")}</p>}
          {can_manage && mode !== "sandbox" && <p className="text-sm text-muted">{t(locale, "paymentsOff")}</p>}
          {plans.length === 0 ? (
            <p className="text-sm text-muted">{t(locale, "noPaidPlans")}</p>
          ) : (
            <ul className="grid gap-4 md:grid-cols-2" aria-label={t(locale, "plansTitle")}>
              {plans.map((p) => {
                const current = plan?.code === p.code;
                return (
                  <li
                    key={p.code}
                    className={cn(
                      "flex flex-col gap-4 rounded-xl border p-4",
                      current ? "border-accent/60 bg-raised" : "border-line bg-surface-2/50",
                    )}
                  >
                    <div>
                      <p className="font-display text-lg font-semibold text-fg-strong">{p.name}</p>
                      <p className="mt-1 flex flex-wrap gap-x-3 text-sm text-fg-2">
                        {p.prices.map((price) => (
                          <span key={price.id}>
                            <span className="text-xl font-semibold text-fg-strong">
                              {formatMoney(price.amount_minor, price.currency, locale)}
                            </span>{" "}
                            {t(locale, "perMonth")}
                          </span>
                        ))}
                      </p>
                    </div>
                    <Limits locale={locale} plan={p} />
                    <div className="mt-auto flex flex-col gap-2">
                      {p.prices.map((price) => (
                        <Button
                          key={price.id}
                          variant={price.currency === "BDT" ? "primary" : "outline"}
                          disabled={!payable || busy !== null}
                          onClick={() => pay(price.id)}
                        >
                          {busy === price.id
                            ? t(locale, "working")
                            : t(locale, price.currency === "BDT" ? "payBdt" : "payUsd")}
                        </Button>
                      ))}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
      </div>

      {can_manage && (
        <Card className="flex flex-col gap-4">
          <CardTitle>{t(locale, "paymentsTitle")}</CardTitle>
          {payments.length === 0 ? (
            <p className="text-sm text-muted">{t(locale, "noPayments")}</p>
          ) : (
            <ul className="flex flex-col divide-y divide-line rounded-lg border border-line" aria-label={t(locale, "paymentsTitle")}>
              {payments.map((pay) => (
                <li key={pay.id} className="flex flex-wrap items-center gap-3 px-3 py-2.5 text-sm">
                  <span className="w-28 shrink-0 text-muted">
                    {new Date(pay.created_at).toLocaleDateString(locale === "bn" ? "bn-BD" : "en-GB")}
                  </span>
                  <span className="min-w-0 flex-1 text-fg">{pay.plan}</span>
                  <span className="font-medium tabular-nums text-fg-strong">
                    {formatMoney(pay.amount_minor, pay.currency, locale)}
                  </span>
                  <Badge tone={pay.status === "paid" ? "ok" : pay.status === "pending" ? "neutral" : "error"}>
                    {t(locale, `payStatus_${pay.status}`)}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}
    </div>
  );
}
