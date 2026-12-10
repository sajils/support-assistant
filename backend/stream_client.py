import json

# httpx is an HTTP client that supports streaming responses
import httpx

API = "http://localhost:8000"
TOKEN = "demo-token-cust-001"   # signed in as CUST-001


def main():
    conversation_id = None   # the server creates one on the first message

    # A timeout long enough for multi-step agent replies
    with httpx.Client(timeout=120) as client:
        while True:
            message = input("You: ").strip()
            if message.lower() in {"quit", "exit"}:
                break

            print("Assistant: ", end="", flush=True)

            # client.stream keeps the connection open and gives us lines as they arrive
            with client.stream(
                "POST", f"{API}/v1/chat/stream",
                json={"conversation_id": conversation_id, "message": message},
                headers={"Authorization": f"Bearer {TOKEN}"},
            ) as response:
                # Stop with a clear error for 401, 404, 422 and so on
                if response.status_code == 429:
                    wait = response.headers.get("Retry-After", "a few")
                    print(f"Too many requests. Please wait {wait} seconds.\n")
                    continue

                response.raise_for_status()

                for line in response.iter_lines():
                    # SSE events start with "data: "; skip the blank separator lines
                    if not line.startswith("data: "):
                        continue

                    # line[6:] removes the "data: " prefix, leaving the JSON
                    event = json.loads(line[6:])

                    if event["type"] == "start":
                        conversation_id = event["conversation_id"]       # remember for next turn
                    elif event["type"] == "text":
                        print(event["text"], end="", flush=True)         # word-by-word output
                    elif event["type"] == "tool":
                        print(f"\n   [using {event['name']}...]\n   ", end="", flush=True)
                    elif event["type"] == "error":
                        print(event["message"], end="")
            print("\n")


if __name__ == "__main__":
    main()