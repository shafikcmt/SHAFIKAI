import { t } from "@/lib/i18n";

describe("i18n", () => {
  it("returns Bangla when available and falls back to English", () => {
    expect(t("bn", "loginTitle")).toBe("লগ ইন");
    expect(t("en", "loginTitle")).toBe("Log in");
    expect(t("bn", "api")).toBe("API");
  });
});
