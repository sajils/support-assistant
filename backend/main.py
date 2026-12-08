import os

from anthropic.types import MessageParam

from app.agent import run_agent
from app.audit import audit, new_conversation_id
from app.context import RequestContext


def main():
    # In a real app, customer_id comes from login. Here it's a setting for the demo.
    context = RequestContext(
        customer_id=os.environ.get("DEMO_CUSTOMER_ID", "CUST-001"),
        conversation_id=new_conversation_id(),
    )
    messages: list[MessageParam] = []
    print(f"FreshCart support (customer {context.customer_id}, conversation {context.conversation_id}). "
          "Type 'quit' to exit.\n")

    while True:
        user_input = input("You: ").strip()
        if user_input.lower() in {"quit", "exit"}:
            break
        audit("user_message", conversation_id=context.conversation_id,
              customer_id=context.customer_id, message=user_input)
        messages.append({"role": "user", "content": user_input})
        print("Assistant:", run_agent(messages, context), "\n")


if __name__ == "__main__":
    main()