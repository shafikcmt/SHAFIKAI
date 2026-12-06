import { expect, test } from "@playwright/test";

test("push-to-talk records only while held, fills the message, and read-aloud plays", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Name").fill("Gus");
  await page.getByLabel("Email").fill(`voice-${Date.now()}@example.com`);
  await page.getByLabel(/^Password/).fill("Str0ng-e2e-passphrase-5");
  await page.getByRole("button", { name: "Sign up" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await page.getByRole("link", { name: "Chat" }).click();

  // Count live microphone tracks from the page's point of view.
  await page.evaluate(() => {
    const w = window as unknown as { __live: number };
    w.__live = 0;
    const orig = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
    navigator.mediaDevices.getUserMedia = async (c) => {
      const stream = await orig(c);
      stream.getTracks().forEach((t) => {
        w.__live++;
        const stop = t.stop.bind(t);
        t.stop = () => {
          w.__live--;
          stop();
        };
      });
      return stream;
    };
  });
  const live = () => page.evaluate(() => (window as unknown as { __live: number }).__live);

  const mic = page.getByRole("button", { name: "Hold to talk" });
  await expect(page.getByTestId("mic-status")).toBeEmpty();
  expect(await live()).toBe(0); // nothing recording before the press

  await mic.hover();
  await page.mouse.down();
  await expect(page.getByTestId("mic-status")).toContainText("Recording");
  expect(await live()).toBe(1);
  await page.waitForTimeout(1200);
  await page.mouse.up();

  await expect(page.getByLabel("Message")).toHaveValue(/\[mock transcript:en:/);
  await expect(page.getByTestId("mic-status")).toBeEmpty();
  expect(await live()).toBe(0); // microphone fully released after release

  // send it, then read the reply aloud
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByTestId("messages")).toContainText("[Assistant|en]");
  const spoken = page.waitForResponse((r) => r.url().includes("/voice/speak/") && r.status() === 200);
  await page.getByRole("button", { name: "Read aloud" }).first().click();
  expect((await spoken).headers()["content-type"]).toBe("audio/wav");

  await page.getByRole("link", { name: "Settings" }).click();
  await expect(page.getByTestId("voice-usage")).toContainText("/ 5.0 minutes");
});
