"use client";

import { useRouter } from "next/navigation";

import { AuthForm } from "@/components/auth-form";
import { apiFetch, resetCsrfCache } from "@/lib/client";

export default function SignupPage() {
  const router = useRouter();
  return (
    <AuthForm
      title="Create your account"
      submitLabel="Sign up"
      fields={[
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
