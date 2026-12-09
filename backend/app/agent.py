# asyncio lets us run blocking work in a background thread
import asyncio
import time

from .audit import audit
from .context import RequestContext
from .llm import async_client, client, MODEL
from .prompts import PROMPT_VERSION, SYSTEM_PROMPT
from .tools import TOOLS, run_tool

# Hard limit on model calls per customer message
MAX_STEPS = 5

# What the customer sees if the limit is reached
FALLBACK = "Sorry, I couldn't complete that. I'll pass this to a colleague."


def execute_tools(content, context: RequestContext, step: int) -> list[dict]:
    """Run every tool the model asked for. Shared by the terminal and streaming agents."""
    tool_results = []

    # The model's reply can contain several blocks; we only act on tool requests
    for block in content:
        if block.type == "tool_use":
            started = time.perf_counter()

            # Run the tool with the TRUSTED context (from our code, not the model)
            output, is_error = run_tool(block.name, block.input, context)

            # Record exactly what happened
            audit("tool_call", conversation_id=context.conversation_id, customer_id=context.customer_id,
                  step=step, tool=block.name, input=block.input, output=output[:500], is_error=is_error,
                  latency_ms=round((time.perf_counter() - started) * 1000))
            print(f"[audit] step={step} tool={block.name} error={is_error}")

            # The result must quote the id of the request it answers
            tool_results.append({"type": "tool_result", "tool_use_id": block.id,
                                 "content": output, "is_error": is_error})
    return tool_results


def run_agent(messages: list[dict], context: RequestContext) -> str:
    """Terminal version: waits for the whole reply. Used by main.py and injection_tests.py."""
    for step in range(MAX_STEPS):
        started = time.perf_counter()
        response = client.messages.create(
            model=MODEL, max_tokens=2000, system=SYSTEM_PROMPT, tools=TOOLS, messages=messages,
        )
        audit("llm_call", conversation_id=context.conversation_id, customer_id=context.customer_id,
              step=step, model=MODEL, prompt_version=PROMPT_VERSION, stop_reason=response.stop_reason,
              input_tokens=response.usage.input_tokens, output_tokens=response.usage.output_tokens,
              latency_ms=round((time.perf_counter() - started) * 1000), streamed=False)

        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            answer = "".join(b.text for b in response.content if b.type == "text")
            audit("final_answer", conversation_id=context.conversation_id, step=step, answer=answer)
            return answer

        # Run the tools and send the results back
        messages.append({"role": "user", "content": execute_tools(response.content, context, step)})

    audit("step_limit_reached", conversation_id=context.conversation_id, max_steps=MAX_STEPS)
    return FALLBACK


async def stream_agent(messages: list[dict], context: RequestContext):
    """Streaming version: an async generator that YIELDS events as they happen.

    Events (dictionaries):
      {"type": "text", "text": "..."}   a piece of the reply
      {"type": "tool", "name": "..."}   a tool is about to run (for "checking..." messages in the UI)
      {"type": "done"}                  the reply is complete
    """
    for step in range(MAX_STEPS):
        started = time.perf_counter()

        # Open a streaming call. "async with" closes the stream cleanly when we're done.
        async with async_client.messages.stream(
            model=MODEL, max_tokens=2000, system=SYSTEM_PROMPT, tools=TOOLS, messages=messages,
        ) as stream:

            # text_stream gives us each small piece of text the moment it's generated.
            # "async for" is like "for await (const x of stream)" in JavaScript.
            async for text in stream.text_stream:
                # yield sends this event to whoever is consuming the generator (the API),
                # then pauses here until they ask for the next one
                yield {"type": "text", "text": text}

            # After the text, collect the complete message (including any tool requests)
            response = await stream.get_final_message()

        audit("llm_call", conversation_id=context.conversation_id, customer_id=context.customer_id,
              step=step, model=MODEL, prompt_version=PROMPT_VERSION, stop_reason=response.stop_reason,
              input_tokens=response.usage.input_tokens, output_tokens=response.usage.output_tokens,
              latency_ms=round((time.perf_counter() - started) * 1000), streamed=True)

        # Keep the full reply in the history, exactly as before
        messages.append({"role": "assistant", "content": response.content})

        # No tool requested: the answer is complete
        if response.stop_reason != "tool_use":
            answer = "".join(b.text for b in response.content if b.type == "text")
            audit("final_answer", conversation_id=context.conversation_id, step=step, answer=answer)
            yield {"type": "done"}
            return

        # Tell the UI which tools are about to run
        for block in response.content:
            if block.type == "tool_use":
                yield {"type": "tool", "name": block.name}

        # Tools are SYNCHRONOUS (database, embeddings). Running them directly here would
        # freeze the event loop and block every other customer. to_thread runs them
        # in a background thread while the server keeps serving other requests.
        tool_results = await asyncio.to_thread(execute_tools, response.content, context, step)
        messages.append({"role": "user", "content": tool_results})

    # Step limit reached
    audit("step_limit_reached", conversation_id=context.conversation_id, max_steps=MAX_STEPS)
    yield {"type": "text", "text": FALLBACK}
    yield {"type": "done"}