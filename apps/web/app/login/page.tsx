"use client";

import { Suspense } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";

import { AuthForm } from "@/components/auth-form";
import { apiFetch, resetCsrfCache, safeNext } from "@/lib/client";

function LoginForm() {
  const router = useRouter();
  const next = safeNext(useSearchParams().get("next"));
  return (
    <>
      <AuthForm
        title="Log in"
        submitLabel="Log in"
        fields={[
          { name: "email", label: "Email", type: "email", autoComplete: "email" },
          { name: "password", label: "Password", type: "password", autoComplete: "current-password" },
        ]}
        onSubmit={async (v) => {
          await apiFetch("/api/auth/login/", { method: "POST", body: v });
          resetCsrfCache(); // CSRF token rotates on login
          router.push(next);
        }}
        footer={{ href: "/signup", label: "Create an account" }}
      />
      <p className="text-center text-sm">
        <Link href="/forgot-password" className="underline">
          Forgot password?
        </Link>
      </p>
    </>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}
