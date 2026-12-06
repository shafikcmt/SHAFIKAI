"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { AuthForm } from "@/components/auth-form";
import { apiFetch, resetCsrfCache } from "@/lib/client";

export default function SignupPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"invite" | "open" | null>(null);

  useEffect(() => {
    apiFetch<{ mode: "invite" | "open" }>("/api/auth/registration/")
      .then((r) => setMode(r.mode))
      .catch(() => setMode("invite")); // fail closed: ask for the code
  }, []);

  if (!mode) return <p className="p-6 text-sm text-zinc-600">Loading…</p>;
  return (
    <AuthForm
      title={mode === "invite" ? "Create your account (invite only)" : "Create your account"}
      submitLabel="Sign up"
      fields={[
        ...(mode === "invite"
          ? [{ name: "invite_code", label: "Invite code", autoComplete: "off" }]
          : []),
        { name: "first_name", label: "Name", autoComplete: "given-name" },
        { name: "email", label: "Email", type: "email", autoComplete: "email" },
        { name: "password", label: "Password (min 10 characters)", type: "password", autoComplete: "new-password" },
      ]}
      onSubmit={async (v) => {
        await apiFetch("/api/auth/signup/", { method: "POST", body: v });
        resetCsrfCache();
        router.push("/dashboard");
      }}
      footer={{ href: "/login", label: "Already have an account? Log in" }}
    />
  );
}
