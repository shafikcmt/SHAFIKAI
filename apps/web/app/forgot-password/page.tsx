"use client";

import { AuthForm } from "@/components/auth-form";
import { apiFetch } from "@/lib/client";

export default function ForgotPasswordPage() {
  return (
    <AuthForm
      title="Reset your password"
      submitLabel="Send reset link"
      fields={[{ name: "email", label: "Email", type: "email", autoComplete: "email" }]}
      onSubmit={async (v) => {
        await apiFetch("/api/auth/password-reset/", { method: "POST", body: v });
        return "If the account exists, a reset link was sent.";
      }}
      footer={{ href: "/login", label: "Back to log in" }}
    />
  );
}
