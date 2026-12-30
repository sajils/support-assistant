interface HeaderProps {
  onNewChat: () => void;
  canReset: boolean;
}

export function Header({ onNewChat, canReset }: HeaderProps) {
  return (
    <header className="flex items-center justify-between border-b border-gray-200 bg-white px-4 py-3">
      <div className="flex items-center gap-3">
        <div className="flex h-9 w-9 items-center justify-center rounded-full bg-brand text-lg font-bold text-white" aria-hidden="true">
          F
        </div>
        <div>
          <h1 className="text-base font-semibold text-gray-900">FreshCart Support</h1>
          <p className="text-xs text-gray-500">Orders, deliveries and complaints</p>
        </div>
      </div>
      <button
        type="button"
        onClick={onNewChat}
        disabled={!canReset}
        className="rounded-md border border-gray-300 px-3 py-1.5 text-sm text-gray-700 hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-50"
      >
        New chat
      </button>
    </header>
  );
}
