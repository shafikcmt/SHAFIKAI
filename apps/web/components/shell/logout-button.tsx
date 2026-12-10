"use client";

import { createClient } from "@shafik/api-client";
import { useRouter } from "next/navigation";
import { useState } from "react";

export function LogoutButton({ label }: { label: string }) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  return (
    <button
      type="button"
      disabled={pending}
      onClick={async () => {
        setPending(true);
        try {
          await createClient().logout();
        } finally {
          router.push("/login");
          router.refresh();
        }
      }}
      className="w-full rounded-lg border border-slate-700 px-3 py-2 text-left text-sm text-slate-200 hover:bg-slate-800"
    >
      {label}
    </button>
  );
}
