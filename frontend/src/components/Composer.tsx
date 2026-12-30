import { useState, type FormEvent, type KeyboardEvent } from "react";
import { MAX_MESSAGE_LENGTH } from "../config";

interface ComposerProps {
  onSend: (text: string) => void;
  onStop: () => void;
  isStreaming: boolean;
  retryIn: number;
}

export function Composer({ onSend, onStop, isStreaming, retryIn }: ComposerProps) {
  const [text, setText] = useState("");
  const blocked = retryIn > 0;
  const canSend = text.trim().length > 0 && !isStreaming && !blocked;

  const submit = (event?: FormEvent) => {
    event?.preventDefault();
    if (!canSend) return;
    onSend(text);
    setText("");
  };

  // Enter sends; Shift+Enter adds a new line
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  };

  return (
    <form onSubmit={submit} className="border-t border-gray-200 bg-white p-3">
      <div className="mx-auto flex max-w-2xl items-end gap-2">
        <label htmlFor="composer" className="sr-only">Message</label>
        <textarea
          id="composer"
          rows={1}
          value={text}
          maxLength={MAX_MESSAGE_LENGTH}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder={blocked ? `Please wait ${retryIn}s…` : "Type your message…"}
          disabled={blocked}
          className="max-h-40 min-h-[2.5rem] flex-1 resize-none rounded-xl border border-gray-300 px-3 py-2 text-sm focus:border-brand focus:outline-none focus:ring-1 focus:ring-brand disabled:bg-gray-50"
        />
        {isStreaming ? (
          <button type="button" onClick={onStop} className="rounded-xl bg-gray-800 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700">
            Stop
          </button>
        ) : (
          <button
            type="submit"
            disabled={!canSend}
            className="rounded-xl bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark disabled:cursor-not-allowed disabled:opacity-50"
          >
            {blocked ? `${retryIn}s` : "Send"}
          </button>
        )}
      </div>
      {text.length > MAX_MESSAGE_LENGTH * 0.9 && (
        <p className="mx-auto mt-1 max-w-2xl text-right text-[11px] text-gray-500">
          {text.length}/{MAX_MESSAGE_LENGTH}
        </p>
      )}
    </form>
  );
}
