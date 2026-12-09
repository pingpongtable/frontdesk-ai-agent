import { parseBlock, readSse } from "./sse";

describe("sse", () => {
  it("parses events split across chunks", async () => {
    const enc = new TextEncoder();
    const parts = ['event: delta\ndata: {"text":"Hel', 'lo"}\n\nevent: done\ndata: {"ok":true}\n\n'];
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        for (const p of parts) controller.enqueue(enc.encode(p));
        controller.close();
      },
    });
    const events = [];
    for await (const e of readSse(body)) events.push(e);
    expect(events).toEqual([
      { event: "delta", data: { text: "Hello" } },
      { event: "done", data: { ok: true } },
    ]);
  });

  it("ignores blocks without data", () => {
    expect(parseBlock(": keep-alive")).toBeNull();
  });
});
