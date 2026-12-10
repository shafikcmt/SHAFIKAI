"use client";

import { ApiError } from "@shafik/api-client";
import { useState } from "react";

/** Shared submit state for auth forms: pending flag, field errors and a top-level message. */
export function useSubmit(genericError: string) {
  const [pending, setPending] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<void>) {
    setPending(true);
    setFieldErrors({});
    setError(null);
    try {
      await action();
    } catch (err) {
      if (err instanceof ApiError) {
        const fields = err.fieldErrors;
        setFieldErrors(fields);
        if (Object.keys(fields).length === 0 || "non_field_errors" in fields) {
          setError(err.status === 429 ? err.message : (err.message ?? genericError));
        }
      } else {
        setError(genericError);
      }
    } finally {
      setPending(false);
    }
  }

  return { pending, fieldErrors, error, run };
}
