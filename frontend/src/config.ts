// Settings come from Vite env vars (VITE_ prefix) with local-dev defaults.
export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000";

// Demo bearer token. The backend maps it to a sample customer (CUST-001).
export const DEMO_TOKEN: string = import.meta.env.VITE_DEMO_TOKEN ?? "demo-token-cust-001";

// Must match the backend's ChatRequest.message max_length.
export const MAX_MESSAGE_LENGTH = 2000;

export const SUGGESTED_PROMPTS = [
  "Where's my order ORD-1234?",
  "My order hasn't arrived",
  "ORD-5678 was missing the milk and the eggs were smashed",
];
