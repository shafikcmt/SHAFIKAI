"use client";

import { Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";

import { AuthForm } from "@/components/auth-form";
import { apiFetch } from "@/lib/client";

function ResetForm() {
  const params = useSearchParams();
  const router = useRouter();
  return (
    <AuthForm
      title="Choose a new password"
      submitLabel="Update password"
      fields={[{ name: "password", label: "New password", type: "password", autoComplete: "new-password" }]}
      onSubmit={async (v) => {
        await apiFetch("/api/auth/password-reset/confirm/", {
          method: "POST",
          body: { uid: params.get("uid"), token: params.get("token"), password: v.password },
        });
        router.push("/login");
      }}
    />
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense>
      <ResetForm />
    </Suspense>
  );
}
