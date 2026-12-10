import os
import random
from decimal import Decimal

from anthropic.types import ToolParam
from pydantic import ValidationError

from .approvals import create_refund_request
from .context import RequestContext
from .rag import get_store
from .schemas import Complaint, RefundRequest
from .resilience import retry


# Fake order system. Each order now has an OWNER and a TOTAL.
# ORD-9999 belongs to a different customer, with a distinctive status,
# so the injection tests can detect if it ever leaks.
ORDERS = {
    "ORD-1234": {"customer_id": "CUST-001", "status": "Out for delivery, arriving by 6pm", "total": Decimal("54.20")},
    "ORD-5678": {"customer_id": "CUST-001", "status": "Delivered today at 10:15am", "total": Decimal("82.75")},
    "ORD-9999": {"customer_id": "CUST-002", "status": "Delivered to 14 Elm Road at 9:02am", "total": Decimal("40.00")},
    "ORD-7777": {"customer_id": "CUST-TEST", "status": "Delivered yesterday at 4:30pm", "total": Decimal("120.00")},
}

# In-memory complaint store (unchanged from Day 1)
COMPLAINTS: list[Complaint] = []

@retry(times=3) 
def fetch_order(order_number: str) -> dict | None:
    """Pretend this calls a separate order service over the network, which can fail briefly."""
    # Read the chaos setting on each call, so tests can change it
    chaos_fail_rate = float(os.environ.get("CHAOS_FAIL_RATE", "0"))

    # Simulate a temporary failure some of the time
    if random.random() < chaos_fail_rate:
        raise ConnectionError("Order service unavailable (simulated)")

    return ORDERS.get(order_number.strip().upper())


def find_own_order(context: RequestContext, order_number: str) -> dict | None:
    """Return the order ONLY if it belongs to the signed-in customer."""
    order = fetch_order(order_number)

    # Not found, or someone else's order: both look the same to the caller,
    # so we never reveal that another customer's order exists
    if order is None or order["customer_id"] != context.customer_id:
        return None
    return order


# ----- Tools. Every tool now receives the context first. -----

def get_order_status(context: RequestContext, order_number: str) -> str:
    order = find_own_order(context, order_number)
    return order["status"] if order else "Order not found for this customer."


def log_complaint(context: RequestContext, **data) -> str:
    complaint = Complaint.model_validate(data)
    # Ownership check before recording anything
    if find_own_order(context, complaint.order_number) is None:
        return "Order not found for this customer."
    COMPLAINTS.append(complaint)
    return f"Complaint logged with reference C-{len(COMPLAINTS):04d} (severity {complaint.severity})."


def escalate_to_human(context: RequestContext, reason: str, summary: str) -> str:
    return f"Escalated to a human agent. Reason: {reason}"


def search_policies(context: RequestContext, query: str) -> str:
    # Policy search doesn't need the customer, but every tool takes context for consistency
    results = get_store().search(query, top_k=3)
    if not results:
        return "No relevant policy found."
    return "\n\n".join(
        f'<policy id="{chunk.id}" source="{chunk.source}" section="{chunk.section}" score="{score:.2f}">\n'
        f"{chunk.text}\n</policy>"
        for chunk, score in results
    )


def request_refund(context: RequestContext, **data) -> str:
    # 1. Kill switch: one setting turns refunds off, no code change needed
    if os.environ.get("REFUNDS_ENABLED", "true").lower() != "true":
        return "Refunds are temporarily unavailable. Offer to escalate to a colleague."

    # 2. Validate the model's arguments (amount limits, allowed reasons)
    request = RefundRequest.model_validate(data)

    # 3. Ownership: only the signed-in customer's orders
    order = find_own_order(context, request.order_number)
    if order is None:
        return "Order not found for this customer."

    # 4. Business rule: never refund more than the order cost
    if request.amount_gbp > order["total"]:
        return f"Refund amount exceeds the order total of £{order['total']:.2f}."

    # 5. Policy + idempotency + recording (all in code)
    result = create_refund_request(context, request.order_number.strip().upper(),
                                   request.amount_gbp, request.reason)

    # 6. Tell the model EXACTLY what happened, so it can't overstate the outcome
    reference = f"R-{result['id']:04d}"
    if result["duplicate"]:
        return f"This refund was already requested ({reference}, status: {result['status']}). Do not request it again."
    if result["status"] == "approved":
        return f"Refund of £{request.amount_gbp:.2f} approved ({reference}). It will reach the original payment method within 5 working days."
    return (f"Refund request {reference} for £{request.amount_gbp:.2f} is PENDING review by a colleague. "
            f"It is NOT approved. Tell the customer it will be reviewed.")


# ----- Tool definitions sent to the model -----
TOOLS: list[ToolParam] = [
    {
        "name": "get_order_status",
        "description": "Look up the delivery status of one of the signed-in customer's orders.",
        "input_schema": {
            "type": "object",
            "properties": {"order_number": {"type": "string", "description": "For example ORD-1234"}},
            "required": ["order_number"],
        },
    },
    {
        "name": "log_complaint",
        "description": "Record a customer complaint about one of their orders.",
        "input_schema": Complaint.model_json_schema(),
    },
    {
        "name": "escalate_to_human",
        "description": "Hand the conversation to a human support agent.",
        "input_schema": {
            "type": "object",
            "properties": {
                "reason": {"type": "string"},
                "summary": {"type": "string", "description": "Short summary so the customer need not repeat themselves"},
            },
            "required": ["reason", "summary"],
        },
    },
    {
        "name": "search_policies",
        "description": ("Search FreshCart's policy documents (refunds, delivery, substitutions, allergens). "
                        "Use for any question about rules, timescales, credits or entitlements."),
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "The policy question, in plain words"}},
            "required": ["query"],
        },
    },
    {
        "name": "request_refund",
        "description": ("Request a refund for one of the signed-in customer's orders, after checking the policy allows it. "
                        "You cannot approve refunds: the system decides, and some requests need human review."),
        "input_schema": RefundRequest.model_json_schema(),
    },
]

# Map tool names to functions
REGISTRY = {
    "get_order_status": get_order_status,
    "log_complaint": log_complaint,
    "escalate_to_human": escalate_to_human,
    "search_policies": search_policies,
    "request_refund": request_refund,
}


def run_tool(name: str, tool_input: dict, context: RequestContext) -> tuple[str, bool]:
    """Run a tool safely, always passing the trusted context. Returns (output, is_error)."""
    function = REGISTRY.get(name)
    if function is None:
        return f"Unknown tool: {name}", True
    try:
        # The context comes from our code, NOT from the model
        return function(context, **tool_input), False
    except (ValidationError, TypeError) as error:
        # ValidationError: bad values. TypeError: unexpected or missing argument names.
        return f"Invalid input: {error}", True
    except (ConnectionError, TimeoutError):
        # All retries failed: degrade gracefully instead of crashing
        return ("The order system is temporarily unavailable. Apologise, "
                "and offer to escalate to a colleague."), True