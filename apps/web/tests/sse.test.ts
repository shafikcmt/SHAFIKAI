import { describe, expect, it } from "vitest";

import { parseSse } from "@/lib/sse";

function streamOf(chunks: string[]) {
  const enc = new TextEncoder();
  return new ReadableStream<Uint8Array>({
    start(c) {
      chunks.forEach((x) => c.enqueue(enc.encode(x)));
      c.close();
    },
  });
}

describe("parseSse", () => {
  it("parses events split across arbitrary chunk boundaries", async () => {
    const raw = 'event: delta\ndata: {"text":"Hi "}\n\nevent: done\ndata: {"output_tokens":2}\n\n';
    const events = [];
    for await (const e of parseSse(streamOf([raw.slice(0, 13), raw.slice(13, 40), raw.slice(40)]))) {
      events.push(e);
    }
    expect(events).toEqual([
      { event: "delta", data: { text: "Hi " } },
      { event: "done", data: { output_tokens: 2 } },
    ]);
  });
});
