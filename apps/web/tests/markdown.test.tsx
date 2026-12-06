import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Markdown } from "@/components/markdown";

describe("Markdown XSS safety", () => {
  it("does not render script tags or inline handlers", () => {
    const { container } = render(
      <Markdown>{'<script>window.__pwned=1</script><img src=x onerror="window.__pwned=1">hi'}</Markdown>,
    );
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("[onerror]")).toBeNull();
    expect(container.innerHTML).not.toMatch(/onerror/i);
    expect((window as unknown as { __pwned?: number }).__pwned).toBeUndefined();
  });
  it("strips javascript: links", () => {
    const { container } = render(<Markdown>{"[click](javascript:alert(1))"}</Markdown>);
    const a = container.querySelector("a");
    expect(a?.getAttribute("href") ?? "").not.toMatch(/^javascript:/i);
  });
  it("renders code blocks and safe links", () => {
    const { container } = render(<Markdown>{"```py\nprint(1)\n```\n\n[ok](https://example.com)"}</Markdown>);
    expect(container.querySelector("pre code")?.textContent).toContain("print(1)");
    expect(container.querySelector("a")?.getAttribute("href")).toBe("https://example.com");
  });
});
