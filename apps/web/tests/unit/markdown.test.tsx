import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Markdown } from "@/components/chat/markdown";

describe("Markdown (XSS)", () => {
  it("never renders raw HTML from AI output", () => {
    const { container } = render(
      <Markdown text={'Hi <script>alert(1)</script> <img src=x onerror="alert(2)"> <iframe src="https://evil.test"></iframe>'} />,
    );
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("iframe")).toBeNull();
    expect(container.innerHTML).not.toContain("onerror");
  });

  it("drops javascript: and data: links but keeps https links", () => {
    const { container } = render(
      <Markdown text={"[bad](javascript:alert(1)) [data](data:text/html;base64,PHNjcmlwdD4=) [ok](https://example.com)"} />,
    );
    const hrefs = Array.from(container.querySelectorAll("a")).map((a) => a.getAttribute("href") ?? "");
    expect(hrefs.some((h) => h.toLowerCase().startsWith("javascript:"))).toBe(false);
    expect(hrefs.some((h) => h.toLowerCase().startsWith("data:"))).toBe(false);
    expect(hrefs).toContain("https://example.com");
    const ok = container.querySelector('a[href="https://example.com"]');
    expect(ok?.getAttribute("rel")).toContain("noopener");
  });

  it("renders code blocks and lists", () => {
    const { container } = render(<Markdown text={"- one\n- two\n\n```js\nconst a = 1;\n```"} />);
    expect(container.querySelectorAll("li")).toHaveLength(2);
    expect(container.querySelector("pre code")?.textContent).toContain("const a = 1;");
  });
});
