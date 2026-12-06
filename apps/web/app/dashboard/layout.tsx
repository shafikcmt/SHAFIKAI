"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useState } from "react";

import { ApiError, apiFetch, resetCsrfCache, type Me } from "@/lib/client";

const MeContext = createContext<Me | null>(null);
export const useMe = () => useContext(MeContext);

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);

  useEffect(() => {
    apiFetch<Me>("/api/auth/me/")
      .then(setMe)
      .catch((err) => {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          // Keep the destination (e.g. the desktop authorize page); /dashboard is the default anyway.
          const here = window.location.pathname + window.location.search;
          router.replace(here === "/dashboard" ? "/login" : `/login?next=${encodeURIComponent(here)}`);
        }
      });
  }, [router]);

  async function logout() {
    await apiFetch("/api/auth/logout/", { method: "POST" });
    resetCsrfCache();
    router.replace("/login");
  }

  if (!me) return <p className="p-6 text-sm text-zinc-600">Loading…</p>;

  return (
    <MeContext.Provider value={me}>
      <div className="flex min-h-screen">
        <aside className="flex w-56 flex-col gap-2 border-r border-zinc-200 p-4">
          <p className="font-semibold">{process.env.NEXT_PUBLIC_APP_BRAND_NAME ?? "Shafik AI"}</p>
          <nav aria-label="Sidebar" className="flex flex-col gap-1 text-sm">
            <Link href="/dashboard" className="rounded px-2 py-1 hover:bg-zinc-100">
              Home
            </Link>
            <Link href="/dashboard/chat" className="rounded px-2 py-1 hover:bg-zinc-100">
              Chat
            </Link>
            <Link href="/dashboard/memory" className="rounded px-2 py-1 hover:bg-zinc-100">
              Memory
            </Link>
            <Link href="/dashboard/agent" className="rounded px-2 py-1 hover:bg-zinc-100">
              Agent
            </Link>
            <Link href="/dashboard/channels" className="rounded px-2 py-1 hover:bg-zinc-100">
              Channels
            </Link>
            <Link href="/dashboard/devices" className="rounded px-2 py-1 hover:bg-zinc-100">
              Devices
            </Link>
            <Link href="/dashboard/billing" className="rounded px-2 py-1 hover:bg-zinc-100">
              Billing
            </Link>
            <Link href="/dashboard/settings" className="rounded px-2 py-1 hover:bg-zinc-100">
              Settings
            </Link>
          </nav>
          <button onClick={logout} className="mt-auto rounded border border-zinc-300 px-2 py-1 text-sm">
            Log out
          </button>
        </aside>
        <section className="flex-1 p-6">{children}</section>
      </div>
    </MeContext.Provider>
  );
}
