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
      className="w-full rounded-lg border border-line-strong px-3 py-2 text-left text-sm text-fg-2 hover:bg-raised"
    >
      {label}
    </button>
  );
}
