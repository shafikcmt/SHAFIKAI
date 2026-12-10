"use client";

import { ApiError, createDevicesClient, type Device, type PendingDevice } from "@shafik/api-client";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Field, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";

const api = createDevicesClient();

const PLATFORM: Record<Device["platform"], string> = { windows: "Windows", macos: "macOS", linux: "Linux" };

function when(iso: string | null, locale: Locale): string {
  if (!iso) return t(locale, "never");
  return new Date(iso).toLocaleString(locale === "bn" ? "bn-BD" : "en-GB", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function DevicesApp({
  locale,
  workspaceId,
  initial,
  initialCode,
}: {
  locale: Locale;
  workspaceId: string;
  initial: Device[];
  initialCode: string;
}) {
  const [devices, setDevices] = useState(initial);
  const [code, setCode] = useState(initialCode);
  const [pending, setPending] = useState<PendingDevice | null>(null);
  const [outcome, setOutcome] = useState<"approved" | "denied" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function fail(err: unknown, notFound = false) {
    if (notFound && err instanceof ApiError && err.status === 404) setError(t(locale, "codeNotFound"));
    else setError(err instanceof ApiError ? err.message : t(locale, "genericError"));
  }

  async function check(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setOutcome(null);
    try {
      setPending(await api.lookup(code));
    } catch (err) {
      setPending(null);
      fail(err, true);
    } finally {
      setBusy(false);
    }
  }

  async function decide(approve: boolean) {
    if (!pending) return;
    setBusy(true);
    setError(null);
    try {
      await api.decide(workspaceId, pending.user_code, approve);
      setOutcome(approve ? "approved" : "denied");
      setPending(null);
      setCode("");
    } catch (err) {
      fail(err, true);
    } finally {
      setBusy(false);
    }
  }

  async function revoke(id: string) {
    setError(null);
    try {
      const updated = await api.revoke(workspaceId, id);
      setDevices((list) => list.map((d) => (d.id === id ? updated : d)));
    } catch (err) {
      fail(err);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold text-fg-strong">{t(locale, "devicesTitle")}</h1>
        <p className="mt-1 max-w-2xl text-muted">{t(locale, "devicesIntro")}</p>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="flex flex-col gap-4">
          <div>
            <CardTitle>{t(locale, "activateTitle")}</CardTitle>
            <p className="mt-1 text-sm text-muted">{t(locale, "activateIntro")}</p>
          </div>
          {error && <FormAlert>{error}</FormAlert>}
          {outcome && (
            <FormAlert tone="success">
              {t(locale, outcome === "approved" ? "deviceApproved" : "deviceDenied")}
            </FormAlert>
          )}
          {pending ? (
            <div className="flex flex-col gap-4" data-testid="device-request">
              <div className="rounded-lg border border-accent/40 bg-raised p-4">
                <p className="font-semibold text-fg-strong">
                  {t(locale, "deviceAsks")
                    .replace("{name}", pending.name)
                    .replace("{platform}", PLATFORM[pending.platform])}
                </p>
                <p className="mt-1 text-sm text-muted">{t(locale, "deviceAsksHint")}</p>
                <p className="mt-3 font-mono text-lg tracking-widest text-accent">{pending.user_code}</p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button type="button" disabled={busy} onClick={() => decide(true)}>
                  {t(locale, "approveDevice")}
                </Button>
                <Button type="button" variant="outline" disabled={busy} onClick={() => decide(false)}>
                  {t(locale, "denyDevice")}
                </Button>
              </div>
            </div>
          ) : (
            <form onSubmit={check} className="flex flex-col gap-4">
              <Field
                label={t(locale, "deviceCode")}
                name="code"
                value={code}
                onChange={(e) => setCode(e.target.value.toUpperCase())}
                placeholder="BCDF-GHJK"
                autoComplete="off"
                maxLength={9}
                className="font-mono tracking-widest"
                required
              />
              <div>
                <Button type="submit" disabled={busy || code.replace(/[^A-Za-z]/g, "").length !== 8}>
                  {t(locale, "checkCode")}
                </Button>
              </div>
            </form>
          )}
          <p className="text-xs text-muted">{t(locale, "desktopComingSoon")}</p>
        </Card>

        <Card className="flex flex-col gap-4">
          <CardTitle>{t(locale, "yourDevices")}</CardTitle>
          {devices.length === 0 ? (
            <p className="text-sm text-muted">{t(locale, "noDevices")}</p>
          ) : (
            <ul className="flex flex-col divide-y divide-line" aria-label={t(locale, "yourDevices")}>
              {devices.map((device) => (
                <li key={device.id} className="flex flex-wrap items-center gap-3 py-3">
                  <div className="min-w-[10rem] flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="break-words font-medium text-fg-strong">{device.name}</span>
                      <Badge tone={device.active ? "ok" : "neutral"}>
                        {t(locale, device.active ? "activeDevice" : "signedOut")}
                      </Badge>
                    </div>
                    <p className="mt-0.5 text-sm text-muted">
                      {PLATFORM[device.platform]} · {t(locale, "lastSeen")}: {when(device.last_seen_at, locale)}
                    </p>
                  </div>
                  {device.active && (
                    <Button type="button" variant="outline" size="sm" onClick={() => revoke(device.id)}>
                      {t(locale, "revokeDevice")}
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}
