/** Server-side base URL for the API. Inside Docker the web container reaches the api service by name. */
export function apiBaseUrl(): string {
  return process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";
}

export const brandName = process.env.NEXT_PUBLIC_APP_BRAND_NAME || "Shafik AI";
