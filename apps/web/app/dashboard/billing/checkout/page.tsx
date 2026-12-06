"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";

import { apiFetch, formatErrors } from "@/lib/client";

import { useMe } from "../../layout";

function SandboxCheckout() {
  const me = useMe();
  const router = useRouter();
  const params = useSearchParams();
  const [err, setErr] = useState<string | null>(null);
  const plan = params.get("plan") ?? "";
  const currency = params.get("currency") ?? "USD";

  async function pay(outcome: "success" | "failure") {
    setErr(null);
    try {
      await apiFetch(`/api/workspaces/${me?.workspaces[0]?.id}/billing/dev-simulate/`, {
        method: "POST",
        body: { plan, currency, outcome },
      });
      router.push("/dashboard/billing");
    } catch (x) {
      setErr(formatErrors(x));
    }
  }

  return (
    <div className="flex max-w-md flex-col gap-3">
      <h1 className="text-2xl font-semibold">Sandbox checkout</h1>
      <p className="text-sm">This is a fake payment page for development. No real payment is made.</p>
      <p className="text-sm">Plan: <strong>{plan}</strong> ({currency})</p>
      {err && <p role="alert" className="text-sm text-red-700">{err}</p>}
      <div className="flex gap-2">
        <button onClick={() => pay("success")} className="rounded bg-zinc-900 px-3 py-2 text-white">Simulate successful payment</button>
        <button onClick={() => pay("failure")} className="rounded border border-zinc-400 px-3 py-2">Simulate failed payment</button>
      </div>
    </div>
  );
}

export default function CheckoutPage() {
  return (
    <Suspense>
      <SandboxCheckout />
    </Suspense>
  );
}
