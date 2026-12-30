/** Tells the customer up front that they are talking to an AI. */
export function DisclosureBanner() {
  return (
    <div role="note" className="border-b border-green-200 bg-brand-light px-4 py-2 text-center text-xs text-green-900">
      You're chatting with an AI assistant. It can make mistakes; safety and allergy issues are passed to a person.
    </div>
  );
}
