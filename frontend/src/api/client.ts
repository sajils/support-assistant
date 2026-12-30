import { API_URL } from "../config";
import type { StreamEvent } from "./types";

export class ApiError extends Error {
  readonly status: number;
  // Seconds to wait before retrying (from the Retry-After header on a 429)
  readonly retryAfter?: number;

  constructor(status: number, message: string, retryAfter?: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

async function errorFrom(response: Response, fallback: string): Promise<ApiError> {
  let message = fallback;
  try {
    const body = await response.json();
    if (typeof body?.detail === "string") message = body.detail;
  } catch {
    // Body was not JSON: keep the fallback message
  }
  const retryHeader = response.headers.get("Retry-After");
  const retryAfter = retryHeader ? Number(retryHeader) : undefined;
  return new ApiError(response.status, message, Number.isFinite(retryAfter) ? retryAfter : undefined);
}

interface StreamOptions {
  message: string;
  conversationId: string | null;
  token: string;
  signal: AbortSignal;
}

/** POST a message and yield each SSE event as it arrives. */
export async function* streamChat({ message, conversationId, token, signal }: StreamOptions): AsyncGenerator<StreamEvent> {
  const response = await fetch(`${API_URL}/v1/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ conversation_id: conversationId, message }),
    signal,
  });
  if (!response.ok || !response.body) {
    throw await errorFrom(response, "The assistant is unavailable. Please try again.");
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    // SSE events are separated by a blank line
    let boundary: number;
    while ((boundary = buffer.indexOf("\n\n")) !== -1) {
      const chunk = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const data = chunk
        .split("\n")
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).trimStart())
        .join("\n");
      if (data) yield JSON.parse(data) as StreamEvent;
    }
  }
}

interface FeedbackOptions {
  conversationId: string;
  helpful: boolean;
  token: string;
}

/** Send a thumbs up or down for the conversation (online evaluation). */
export async function sendFeedback({ conversationId, helpful, token }: FeedbackOptions): Promise<void> {
  const response = await fetch(`${API_URL}/v1/feedback`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ conversation_id: conversationId, helpful }),
  });
  if (!response.ok) {
    throw await errorFrom(response, "Feedback could not be sent");
  }
}
