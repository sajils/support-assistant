export type MessageStatus = "streaming" | "done" | "error" | "stopped";

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  tools: string[];
  status: MessageStatus;
  // The customer's rating of this reply, once given
  feedback?: "up" | "down";
}

/** Events sent by POST /v1/chat/stream as Server-Sent Events. */
export type StreamEvent =
  | { type: "start"; conversation_id: string }
  | { type: "text"; text: string }
  | { type: "tool"; name: string }
  | { type: "done" }
  | { type: "error"; message: string };
