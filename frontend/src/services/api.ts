import type { Meta, ResearchPayload, StreamEvent } from "../types";

async function errorMessage(response: Response): Promise<string> {
  const fallback = `请求失败（HTTP ${response.status}）`;
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) {
      return body.detail
        .map((item) => (item && typeof item === "object" && "msg" in item ? String(item.msg) : ""))
        .filter(Boolean)
        .join("；");
    }
  } catch {
    // Some proxy/server errors are plain text.
  }
  return fallback;
}

export async function fetchMeta(signal?: AbortSignal): Promise<Meta> {
  const response = await fetch("/meta", {
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) throw new Error(await errorMessage(response));
  return (await response.json()) as Meta;
}

/**
 * Consume the /research/stream Server-Sent Events response.
 * Blocks are delimited by a blank line; multi-line `data:` fields are joined.
 */
export async function streamResearch(
  payload: ResearchPayload,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch("/research/stream", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify(payload),
    signal,
  });
  if (!response.ok) throw new Error(await errorMessage(response));
  if (!response.body) throw new Error("当前浏览器不支持流式响应，请使用新版 Edge、Chrome 或 Firefox。");

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  const consumeBlock = (rawBlock: string): boolean => {
    const data = rawBlock
      .split(/\r?\n/)
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice(5).trimStart())
      .join("\n")
      .trim();
    if (!data) return false;
    let event: StreamEvent;
    try {
      event = JSON.parse(data) as StreamEvent;
    } catch {
      console.error("无法解析研究事件", data);
      return false;
    }
    onEvent(event);
    return event.type === "done" || event.type === "error";
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      let match = /\r?\n\r?\n/.exec(buffer);
      while (match) {
        const block = buffer.slice(0, match.index);
        buffer = buffer.slice(match.index + match[0].length);
        if (consumeBlock(block)) return;
        match = /\r?\n\r?\n/.exec(buffer);
      }
      if (done) break;
    }
    if (buffer.trim()) consumeBlock(buffer);
  } finally {
    reader.releaseLock();
  }
}

