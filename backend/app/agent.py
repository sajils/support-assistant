from .llm import client, MODEL
from .prompts import SYSTEM_PROMPT, PROMPT_VERSION
from .tools import TOOLS, run_tool

# Hard limit
MAX_STEPS = 2


def run_agent(messages: list[dict]) -> str:
    """Run one customer turn. The messages list is updated in place with the history."""
    for step in range(MAX_STEPS):
        response = client.messages.create(
            model=MODEL,  # from llm.py (.env or default)
            max_tokens=2000,
            system=SYSTEM_PROMPT, # from prompts.py: rules + style
            tools=TOOLS,  # from tools.py: 3 tool definitions
            messages=messages, # the history 
        )

        # Keep the full reply (all block types) so the history stays valid
        messages.append({"role": "assistant", "content": response.content})

        # Finished: return only the text blocks
        if response.stop_reason != "tool_use":
            return "".join(block.text for block in response.content if block.type == "text")

        # Run every tool the model requested
        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                output, is_error = run_tool(block.name, block.input)

                # Audit log: in production this goes to structured logging
                print(f"[audit] prompt={PROMPT_VERSION} step={step} tool={block.name} "
                      f"input={block.input} error={is_error}")

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": output,
                    "is_error": is_error,   # tells the model this call failed
                })

        # Tool results go back as a user message
        messages.append({"role": "user", "content": tool_results})

    # Safe fallback when the step limit is reached
    return "Sorry, I couldn't complete that. I'll pass this to a human."