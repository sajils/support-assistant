# dataclass writes the constructor for us
from dataclasses import dataclass


# frozen=True makes the object read-only once created,
# so nothing can change who the customer is mid-conversation
@dataclass(frozen=True)
class RequestContext:
    # The signed-in customer (in a real app, this comes from login)
    customer_id: str

    # Groups all audit records for one conversation
    conversation_id: str