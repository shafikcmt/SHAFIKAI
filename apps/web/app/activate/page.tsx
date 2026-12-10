import { redirect } from "next/navigation";

import { getMe } from "@/lib/server-api";

export const dynamic = "force-dynamic";

/** Short link the desktop app opens. Sends the person to the devices page, through login
 * first when needed, keeping the code. */
export default async function ActivatePage({ searchParams }: { searchParams: Promise<{ code?: string }> }) {
  const code = ((await searchParams).code ?? "").replace(/[^A-Za-z-]/g, "").slice(0, 9);
  const target = code ? `/app/devices?code=${code}` : "/app/devices";
  if (!(await getMe())) redirect(`/login?next=${encodeURIComponent(target)}`);
  redirect(target);
}
