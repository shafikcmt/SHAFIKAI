export type Currency = "BDT" | "USD";

/** Money is stored as integer minor units (poisha / cents); format only at the edge. */
export function formatMoney(minor: number, currency: Currency): string {
  const major = (minor / 100).toFixed(2);
  return currency === "BDT" ? `৳${major}` : `$${major}`;
}
