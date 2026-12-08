import time

from anthropic.types import MessageParam, ToolResultBlockParam

from .audit import audit
from .context import RequestContext
from .llm import client, MODEL
from .prompts import SYSTEM_PROMPT, PROMPT_VERSION
from .tools import TOOLS, run_tool

MAX_STEPS = 5



def run_agent(messages: list[MessageParam], context: RequestContext) -> str:
    for step in range(MAX_STEPS):
        started = time.perf_counter()
        response = client.messages.create(
            model=MODEL, max_tokens=2000, system=SYSTEM_PROMPT, tools=TOOLS, messages=messages,
        )
        latency_ms = round((time.perf_counter() - started) * 1000)

        audit("llm_call", conversation_id=context.conversation_id, customer_id=context.customer_id,  # ⭐
              step=step, model=MODEL, prompt_version=PROMPT_VERSION, stop_reason=response.stop_reason,
              input_tokens=response.usage.input_tokens, output_tokens=response.usage.output_tokens,
              latency_ms=latency_ms)

        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            answer = "".join(b.text for b in response.content if b.type == "text")
            audit("final_answer", conversation_id=context.conversation_id, step=step, answer=answer)  # ⭐
            return answer

        tool_results: list[ToolResultBlockParam] = []
        for block in response.content:
            if block.type == "tool_use":
                started = time.perf_counter()
                output, is_error = run_tool(block.name, block.input, context)   # ⭐ context passed in
                audit("tool_call", conversation_id=context.conversation_id, customer_id=context.customer_id,  # ⭐
                      step=step, tool=block.name, input=block.input, output=output[:500], is_error=is_error,
                      latency_ms=round((time.perf_counter() - started) * 1000))
                print(f"[audit] step={step} tool={block.name} error={is_error}")
                tool_results.append({"type": "tool_result", "tool_use_id": block.id,
                                     "content": output, "is_error": is_error})

        messages.append({"role": "user", "content": tool_results})

    audit("step_limit_reached", conversation_id=context.conversation_id, max_steps=MAX_STEPS)  # ⭐
    return "Sorry, I couldn't complete that. I'll pass this to a colleague."