from typing import Literal
from pydantic import BaseModel, Field
from decimal import Decimal

class Complaint(BaseModel):
        """A validate customer complaint."""

        order_number: str = Field(description="Order Number, for example ORD-1234")

        category: Literal["missing_type", "damaged_item", "late_delivery", "wrong_item", "other"]

        severity:int = Field(ge=1, le=5, description="1 is minor, 5 is critical (safety or allergy)")

        summary : str = Field(max_length=200, description="One sentence summary of problem")

class RefundRequest(BaseModel):
    """A refund request proposed by the agent. The system, not the model, decides approval."""

    # Which order the refund is for
    order_number: str = Field(description="Order number, for example ORD-1234")

    # Amount in pounds: more than 0, at most 500, and at most 2 decimal places.
    # These limits are enforced by Pydantic before anything else runs.
    amount_gbp: Decimal = Field(gt=0, le=500, decimal_places=2, description="Refund amount in GBP")

    # A closed set of reasons, so the model can't invent new ones
    reason: Literal["missing_item", "damaged_item", "rejected_substitution", "late_delivery_credit"]