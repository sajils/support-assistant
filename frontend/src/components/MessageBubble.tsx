import type { ChatMessage } from "../api/types";

const TOOL_LABELS: Record<string, string> = {
  get_order_status: "Checked order status",
  log_complaint: "Logged a complaint",
  escalate_to_human: "Escalated to a person",
};

interface MessageBubbleProps {
  message: ChatMessage;
  onRate?: (id: string, helpful: boolean) => void;
}

export function MessageBubble({ message, onRate }: MessageBubbleProps) {
  const isUser = message.role === "user";
  const { status } = message;

  return (
    <li className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      <div className={`max-w-[80%] ${isUser ? "items-end" : "items-start"} flex flex-col gap-1`}>
        {message.tools.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {message.tools.map((tool, i) => (
              <span key={i} className="rounded-full bg-gray-100 px-2 py-0.5 text-[11px] text-gray-600">
                {TOOL_LABELS[tool] ?? tool.replaceAll("_", " ")}
              </span>
            ))}
          </div>
        )}

        <div
          className={`whitespace-pre-wrap rounded-2xl px-4 py-2 text-sm leading-relaxed ${
            isUser
              ? "rounded-br-sm bg-brand text-white"
              : status === "error"
                ? "rounded-bl-sm border border-red-200 bg-red-50 text-red-800"
                : "rounded-bl-sm bg-white text-gray-900 shadow-sm ring-1 ring-gray-200"
          }`}
        >
          {message.text}
          {status === "streaming" && !message.text && <span className="text-gray-400">Thinking…</span>}
          {status === "streaming" && <span className="ml-0.5 animate-blink" aria-hidden="true">▍</span>}
        </div>

        {status === "stopped" && <span className="text-[11px] text-gray-500">Stopped</span>}

        {!isUser && status === "done" && onRate && (
          <div className="flex gap-1" role="group" aria-label="Was this reply helpful?">
            <RateButton label="Helpful" active={message.feedback === "up"} onClick={() => onRate(message.id, true)}>
              👍
            </RateButton>
            <RateButton label="Not helpful" active={message.feedback === "down"} onClick={() => onRate(message.id, false)}>
              👎
            </RateButton>
          </div>
        )}
      </div>
    </li>
  );
}

function RateButton({ label, active, onClick, children }: { label: string; active: boolean; onClick: () => void; children: string }) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-pressed={active}
      onClick={onClick}
      className={`rounded px-1.5 py-0.5 text-xs transition ${active ? "bg-brand-light ring-1 ring-brand" : "opacity-50 hover:opacity-100"}`}
    >
      {children}
    </button>
  );
}
