import { useEffect, useRef } from "react";
import type { ChatMessage } from "../api/types";
import { SUGGESTED_PROMPTS } from "../config";
import { MessageBubble } from "./MessageBubble";

interface MessageListProps {
  messages: ChatMessage[];
  onRate: (id: string, helpful: boolean) => void;
  onSuggest: (text: string) => void;
}

export function MessageList({ messages, onRate, onSuggest }: MessageListProps) {
  const endRef = useRef<HTMLDivElement>(null);

  // Keep the newest text in view while the reply streams in
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  if (messages.length === 0) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-4 p-6 text-center">
        <div>
          <h2 className="text-lg font-semibold text-gray-900">How can we help today?</h2>
          <p className="text-sm text-gray-500">Ask about an order, a delivery or a problem with your groceries.</p>
        </div>
        <div className="flex flex-wrap justify-center gap-2">
          {SUGGESTED_PROMPTS.map((prompt) => (
            <button
              key={prompt}
              type="button"
              onClick={() => onSuggest(prompt)}
              className="rounded-full border border-gray-300 bg-white px-3 py-1.5 text-sm text-gray-700 hover:border-brand hover:text-brand-dark"
            >
              {prompt}
            </button>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto p-4" aria-live="polite">
      <ul className="mx-auto flex max-w-2xl flex-col gap-4">
        {messages.map((message) => (
          <MessageBubble key={message.id} message={message} onRate={onRate} />
        ))}
      </ul>
      <div ref={endRef} />
    </div>
  );
}
