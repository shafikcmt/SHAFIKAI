/** Desktop app sign-in (device flow), the person's devices, and revoking them. */
import { request, type ClientOptions } from "./auth";

export type DevicePlatform = "windows" | "macos" | "linux";

export interface Device {
  id: string;
  name: string;
  platform: DevicePlatform;
  created_at: string;
  last_seen_at: string | null;
  revoked_at: string | null;
  active: boolean;
}

export interface PendingDevice {
  user_code: string;
  name: string;
  platform: DevicePlatform;
  expires_at: string;
}

export function createDevicesClient(opts: ClientOptions = {}) {
  const ws = (id: string) => `/api/workspaces/${id}/devices`;
  return {
    list: (wsId: string) => request<Device[]>("GET", `${ws(wsId)}/`, undefined, opts),
    revoke: (wsId: string, id: string) => request<Device>("POST", `${ws(wsId)}/${id}/revoke/`, undefined, opts),
    lookup: (code: string) =>
      request<PendingDevice>("GET", `/api/devices/activate/?code=${encodeURIComponent(code)}`, undefined, opts),
    decide: (wsId: string, code: string, approve: boolean) =>
      request<{ status: string }>("POST", "/api/devices/activate/", { code, workspace_id: wsId, approve }, opts),
  };
}
