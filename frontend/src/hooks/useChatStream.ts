import { useCallback, useRef, useState } from "react";
import { ApiError, sendFeedback, streamChat } from "../api/client";
import type { ChatMessage } from "../api/types";
import { DEMO_TOKEN } from "../config";
import { useCountdown } from "./useCountdown";

export function useChatStream(token: string = DEMO_TOKEN) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [retryIn, setRetryIn] = useCountdown();
  const abortRef = useRef<AbortController | null>(null);

  const updateMessage = (id: string, change: (m: ChatMessage) => Partial<ChatMessage>) =>
    setMessages((list) => list.map((m) => (m.id === id ? { ...m, ...change(m) } : m)));

  const send = useCallback(
    async (text: string) => {
      const message = text.trim();
      if (!message || isStreaming || retryIn > 0) return;

      setError(null);
      const userMsg: ChatMessage = { id: crypto.randomUUID(), role: "user", text: message, tools: [], status: "done" };
      const replyId = crypto.randomUUID();
      const reply: ChatMessage = { id: replyId, role: "assistant", text: "", tools: [], status: "streaming" };
      setMessages((list) => [...list, userMsg, reply]);
      setIsStreaming(true);

      const controller = new AbortController();
      abortRef.current = controller;
      try {
        for await (const event of streamChat({ message, conversationId, token, signal: controller.signal })) {
          switch (event.type) {
            case "start":
              setConversationId(event.conversation_id);
              break;
            case "text":
              updateMessage(replyId, (m) => ({ text: m.text + event.text }));
              break;
            case "tool":
              updateMessage(replyId, (m) => ({ tools: [...m.tools, event.name] }));
              break;
            case "done":
              updateMessage(replyId, () => ({ status: "done" }));
              break;
            case "error":
              updateMessage(replyId, (m) => ({ status: "error", text: m.text || event.message }));
              break;
          }
        }
        // Stream closed without a terminal event: treat what we have as final
        updateMessage(replyId, (m) => (m.status === "streaming" ? { status: "done" } : {}));
      } catch (err) {
        if (controller.signal.aborted) {
          updateMessage(replyId, () => ({ status: "stopped" }));
        } else if (err instanceof ApiError && err.status === 429) {
          // Rate limited: the turn never ran, so remove both bubbles and start the countdown
          setMessages((list) => list.filter((m) => m.id !== userMsg.id && m.id !== replyId));
          setRetryIn(err.retryAfter ?? 60);
          setError(err.message);
        } else {
          const msg = err instanceof ApiError ? err.message : "Could not reach the assistant. Please check your connection.";
          updateMessage(replyId, (m) => ({ status: "error", text: m.text || msg }));
        }
      } finally {
        abortRef.current = null;
        setIsStreaming(false);
      }
    },
    [conversationId, isStreaming, retryIn, setRetryIn, token],
  );

  const stop = useCallback(() => abortRef.current?.abort(), []);

  const reset = useCallback(() => {
    abortRef.current?.abort();
    setMessages([]);
    setConversationId(null);
    setError(null);
  }, []);

  const rate = useCallback(
    async (id: string, helpful: boolean) => {
      if (!conversationId) return;
      const previous = messages.find((m) => m.id === id)?.feedback;
      updateMessage(id, () => ({ feedback: helpful ? "up" : "down" }));
      try {
        await sendFeedback({ conversationId, helpful, token });
      } catch {
        updateMessage(id, () => ({ feedback: previous }));
        setError("Feedback could not be sent.");
      }
    },
    [conversationId, messages, token],
  );

  return { messages, isStreaming, error, retryIn, send, stop, reset, rate, dismissError: () => setError(null) };
}
