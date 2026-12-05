from pydantic import ValidationError
from .schemas import Complaint
from .rag import get_store

#Fake data , can be modified to real one

ORDERS= {
    "ORDER-1234": "Out for delivery, arriving by 6 PM",
    "ORDER-1111": "Delivered today at 10:30 AM"
}

#in memory store for complaints , to be replaced by data base later 

COMPLAINTS : list[Complaint] =[]

def get_order_status(order_number: str) -> str:
    # Normalise input, then look up 
    return ORDERS.get(order_number.strip().upper(), "Order not found")

def log_complaint(**data) -> str:
    #validate against the pydanatic scehemas 
    complaint= Complaint.model_validate(data)
    ref= f"C-{len(COMPLAINTS):04d}"
    return  f"Complaint logged with reference {ref} (severity {complaint.severity})."

def escalation(reason: str, summary : str) -> str:
    # Create a live ticket in CRM 
    return f"Escalted to human interface:  {reason}"

def search_policies(query: str) -> str:
    results = get_store().search(query, top_k=3)

    if not results:
        return "No relevant data found"

     # Wrap each chunk in tags with its ID, so the model can cite it
    return "\n\n".join(
        f'<policy id="{chunk.id}" source="{chunk.source}" section="{chunk.section}" score="{score:.2f}">\n'
        f"{chunk.text}\n</policy>"
        for chunk, score in results
    ) 

# Tool definitions sent to the model
TOOLS = [
    {
        "name": "get_order_status",
        "description": "Look up the delivery status of an order by its order number.",
        "input_schema": {
            "type": "object",
            "properties": {"order_number": {"type": "string", "description": "For example ORDER-1234"}},
            "required": ["order_number"],
        },
    },
    {
        "name": "log_complaint",
        "description": "Record a customer complaint about an order.",
        # The schema comes straight from the Pydantic model: one source of truth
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
        "description": (
            "Search FreshCart's policy documents (refunds, delivery, substitutions, allergens). "
            "Use for any question about rules, timescales, credits or what customers are entitled to."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "The policy question, in plain words"}
            },
            "required": ["query"],
        },
    },
]

# Map tool names to functions
REGISTRY = {
    "get_order_status": get_order_status,
    "log_complaint": log_complaint,
    "escalate_to_human": escalation,
    "search_policies": search_policies,
}

def run_tool(name: str, tool_input: dict) -> tuple[str, bool]:
    """Run safety checks """
    function = REGISTRY.get(name)
    if function is None:
        return f"Unknown tool: {name}", True
    try:
        return function(**tool_input), False
    
    except ValidationError as error:

        return f"Invalid input:{error}", True

    
    


