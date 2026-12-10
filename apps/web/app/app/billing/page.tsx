import { redirect } from "next/navigation";

import { BillingPanel } from "@/components/billing/billing-panel";
import { cookieLocale, getMe, serverBillingClient } from "@/lib/server-api";

const OUTCOMES = ["success", "failed", "canceled", "pending"] as const;
type Outcome = (typeof OUTCOMES)[number];

export default async function BillingPage({ searchParams }: { searchParams: Promise<{ payment?: string }> }) {
  // Layout and page render in parallel, so the page checks the session too.
  const me = await getMe();
  if (!me) redirect("/login");
  const workspace = me.workspaces[0];
  if (!workspace) redirect("/app");
  const locale = await cookieLocale();
  const { payment } = await searchParams;
  const outcome = OUTCOMES.includes(payment as Outcome) ? (payment as Outcome) : null;
  const overview = await (await serverBillingClient()).overview(workspace.id);
  return <BillingPanel locale={locale} workspaceId={workspace.id} overview={overview} outcome={outcome} />;
}
