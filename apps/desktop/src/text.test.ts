import { pickLang, signInError, tr } from "./text";

describe("desktop text", () => {
  it("picks Bangla only for Bangla browsers", () => {
    expect(pickLang("bn-BD")).toBe("bn");
    expect(pickLang("en-US")).toBe("en");
    expect(pickLang(undefined)).toBe("en");
  });

  it("fills the assistant name", () => {
    expect(tr("en", "hello", { name: "Mitu" })).toBe("Hi, I'm Mitu. Type or tap Speak.");
    expect(tr("bn", "hello", { name: "মিতু" })).toContain("আমি মিতু");
  });

  it("maps sign-in errors to messages", () => {
    expect(signInError("access_denied")).toBe("denied");
    expect(signInError("expired_token")).toBe("expired");
    expect(signInError("device_limit")).toBe("limit");
    expect(signInError("signed_out")).toBe("signedOut");
    expect(signInError("anything")).toBe("error");
  });
});
