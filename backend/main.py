from app.agent import run_agent


def main():
    # The conversation history, kept across turns
    messages: list[dict] = []
    print("FreshCart support. Type 'quit' to exit.\n")

    while True:
        user_input = input("You: ").strip()
        if user_input.lower() in {"quit", "exit"}:
            break
        messages.append({"role": "user", "content": user_input})
        print("Assistant:", run_agent(messages), "\n")


if __name__ == "__main__":
    main()