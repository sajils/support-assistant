import { Composer } from "./components/Composer";
import { DisclosureBanner } from "./components/DisclosureBanner";
import { Header } from "./components/Header";
import { MessageList } from "./components/MessageList";
import { useChatStream } from "./hooks/useChatStream";

function App() {
  const { messages, isStreaming, error, retryIn, send, stop, reset, rate, dismissError } = useChatStream();

  return (
    <div className="flex h-dvh flex-col bg-gray-50">
      <Header onNewChat={reset} canReset={messages.length > 0} />
      <DisclosureBanner />
      <main className="flex min-h-0 flex-1 flex-col">
        <MessageList messages={messages} onRate={rate} onSuggest={send} />
        {error && (
          <div role="alert" className="mx-auto mb-2 flex w-full max-w-2xl items-center justify-between rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900 ring-1 ring-amber-200">
            <span>{retryIn > 0 ? `${error} (${retryIn}s)` : error}</span>
            <button type="button" onClick={dismissError} aria-label="Dismiss" className="ml-2 text-amber-700 hover:text-amber-900">
              ×
            </button>
          </div>
        )}
      </main>
      <Composer onSend={send} onStop={stop} isStreaming={isStreaming} retryIn={retryIn} />
    </div>
  );
}

export default App;
