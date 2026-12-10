/** Plans, subscription and checkout. Payment pages belong to the providers; we only redirect. */
import { request, type ClientOptions } from "./auth";

export interface PlanPrice {
  id: string;
  currency: "BDT" | "USD";
  provider: "sslcommerz" | "paddle";
  amount_minor: number;
}

export interface PlanInfo {
  code: string;
  name: string;
  daily_token_limit: number;
  monthly_token_limit: number;
  max_skills: number;
  max_documents: number;
  max_mailboxes: number;
  max_devices: number;
  monthly_voice_minutes: number;
  monthly_ai_drafts: number;
  monthly_mail_summaries: number;
  prices: PlanPrice[];
}

export interface BillingOverview {
  mode: "disabled" | "sandbox";
  can_manage: boolean;
  plan: PlanInfo | null;
  subscription: {
    plan: string;
    provider: string;
    status: "trial" | "active" | "past_due" | "canceled";
    current_period_end: string | null;
    cancel_at_period_end: boolean;
  } | null;
  plans: PlanInfo[];
  payments: {
    id: string;
    plan: string;
    provider: string;
    amount_minor: number;
    currency: string;
    status: "pending" | "paid" | "failed" | "canceled";
    created_at: string;
  }[];
  credits: number;
}

/** Integer minor units → display string, e.g. 99900 BDT → "৳999", 900 USD → "$9". */
export function formatMoney(minor: number, currency: string, locale = "en"): string {
  return new Intl.NumberFormat(locale === "bn" ? "bn-BD" : "en-US", {
    style: "currency",
    currency,
    minimumFractionDigits: minor % 100 === 0 ? 0 : 2,
  }).format(minor / 100);
}

export function createBillingClient(opts: ClientOptions = {}) {
  const ws = (id: string) => `/api/workspaces/${id}`;
  return {
    overview: (wsId: string) => request<BillingOverview>("GET", `${ws(wsId)}/billing/`, undefined, opts),
    checkout: (wsId: string, priceId: string) =>
      request<{ url: string }>("POST", `${ws(wsId)}/billing/checkout/`, { price_id: priceId }, opts),
  };
}

export interface PlatformOverview {
  window_days: number;
  totals: {
    users: number;
    workspaces: number;
    ai_calls: number;
    tokens: number;
    ai_cost_micros: number;
    platform_ai_cost_micros: number;
    subscriptions: Record<string, number>;
    revenue: { currency: string; amount_minor: number; count: number }[];
  };
  users: {
    id: string;
    email: string;
    name: string;
    joined: string;
    workspaces: number;
    plan: string;
    ai_calls: number;
    tokens: number;
    ai_cost_micros: number;
    paid: Record<string, number>;
  }[];
}

/** Staff-only platform overview. Counts and money only, never customer content. */
export function createPlatformClient(opts: ClientOptions = {}) {
  return {
    overview: (q = "") =>
      request<PlatformOverview>(
        "GET",
        `/api/platform/overview/${q ? `?q=${encodeURIComponent(q)}` : ""}`,
        undefined,
        opts,
      ),
  };
}
