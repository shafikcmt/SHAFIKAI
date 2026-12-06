"use client";

import { useEffect, useState } from "react";

import { apiFetch, formatErrors, type Billing, type Plan } from "@/lib/client";
import { formatMoney, type Currency } from "@/lib/money";

import { useMe } from "../layout";

export default function BillingPage() {
  const me = useMe();
  const ws = me?.workspaces[0]?.id;
  const base = `/api/workspaces/${ws}/billing`;
  const [plans, setPlans] = useState<Plan[]>([]);
  const [billing, setBilling] = useState<Billing | null>(null);
  const [currency, setCurrency] = useState<Currency>("BDT");
  const [version, setVersion] = useState(0);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!ws) return;
    apiFetch<Plan[]>("/api/billing/plans/").then(setPlans);
    apiFetch<Billing>(`${base}/`).then(setBilling);
  }, [ws, base, version]);

  async function act(fn: () => Promise<unknown>) {
    setErr(null);
    try {
      await fn();
      setVersion((v) => v + 1);
    } catch (x) {
      setErr(formatErrors(x));
    }
  }

  async function subscribe(plan: string) {
    setErr(null);
    try {
      const r = await apiFetch<{ checkout_url: string }>(`${base}/checkout/`, {
        method: "POST",
        body: { plan, currency },
      });
      window.location.assign(r.checkout_url);
    } catch (x) {
      setErr(formatErrors(x));
    }
  }

  if (!billing) return <p className="text-sm text-zinc-600">Loading…</p>;
  const sub = billing.subscription;

  return (
    <div className="flex max-w-3xl flex-col gap-4">
      <h1 className="text-2xl font-semibold">Billing</h1>
      <p className="rounded border border-amber-400 bg-amber-50 p-2 text-sm">
        Sandbox mode: no real money moves. {billing.billing_mode === "disabled" && "Billing is currently disabled on this server."}
      </p>
      {err && <p role="alert" className="text-sm text-red-700">{err}</p>}

      <section className="text-sm" data-testid="current-plan">
        <p>
          Current plan: <strong>{billing.effective_plan}</strong>
          {sub && <> — {sub.status}{sub.cancel_at_period_end ? " (ends at period end)" : ""}</>}
        </p>
        {sub?.status === "past_due" && (
          <p className="text-red-700">Your last payment failed. Access continues until {sub.grace_ends_at && new Date(sub.grace_ends_at).toLocaleDateString()}.</p>
        )}
        {sub?.current_period_end && <p>Renews / ends: {new Date(sub.current_period_end).toLocaleDateString()}</p>}
        <p data-testid="credits">Credits: {billing.credit_balance}</p>
        <div className="mt-2 flex gap-2">
          {!sub && (
            <button onClick={() => act(() => apiFetch(`${base}/trial/`, { method: "POST" }))} className="rounded border border-zinc-400 px-3 py-1">
              Start 7-day Pro trial
            </button>
          )}
          {sub && sub.status !== "canceled" && !sub.cancel_at_period_end && (
            <button onClick={() => act(() => apiFetch(`${base}/cancel/`, { method: "POST" }))} className="rounded border border-zinc-400 px-3 py-1">
              Cancel subscription
            </button>
          )}
        </div>
      </section>

      <div className="flex items-center gap-2 text-sm">
        Currency:
        {(["BDT", "USD"] as const).map((c) => (
          <button key={c} onClick={() => setCurrency(c)} aria-pressed={currency === c} className={`rounded border px-2 py-1 ${currency === c ? "bg-zinc-900 text-white" : "border-zinc-300"}`}>
            {c}
          </button>
        ))}
      </div>
      <div className="grid grid-cols-3 gap-3">
        {plans.map((p) => (
          <article key={p.code} aria-label={`${p.name} plan`} className="flex flex-col gap-1 rounded border border-zinc-200 p-3 text-sm">
            <h2 className="text-lg font-semibold">{p.name}</h2>
            <p className="text-xl">{formatMoney(p.prices[currency], currency)}<span className="text-xs text-zinc-500"> /month</span></p>
            <ul className="text-zinc-600">
              <li>{p.entitlements.daily_messages.toLocaleString()} messages/day</li>
              <li>{p.entitlements.daily_tokens.toLocaleString()} tokens/day</li>
              <li>{p.entitlements.monthly_tokens.toLocaleString()} tokens/month</li>
            </ul>
            {p.code !== "free" && (
              <button onClick={() => subscribe(p.code)} disabled={billing.effective_plan === p.code} className="mt-auto rounded bg-zinc-900 px-3 py-1 text-white disabled:opacity-40">
                {billing.effective_plan === p.code ? "Current plan" : `Choose ${p.name}`}
              </button>
            )}
          </article>
        ))}
      </div>

      <section>
        <h2 className="text-lg font-semibold">Payments</h2>
        {billing.payments.length === 0 && <p className="text-sm text-zinc-500">No payments yet.</p>}
        <ul className="text-sm" data-testid="payments">
          {billing.payments.map((p, i) => (
            <li key={i}>
              {new Date(p.created_at).toLocaleDateString()} — {p.plan} — {formatMoney(p.amount_minor, p.currency as Currency)} — {p.status}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
