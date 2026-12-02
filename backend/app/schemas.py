from typing import Literal
from pydantic import BaseModel, Field

class Complaint(BaseModel):
        """A validate customer complaint."""

        order_number: str = Field(description="Order Number, for example ORD-1234")

        category: Literal["missing_type", "damaged_item", "late_delivery", "wrong_item", "other"]

        severity:int = Field(ge=1, le=5, description="1 is minor, 5 is critical (safety or allergy)")

        summary : str = Field(max_length=200, description="One sentence summary of problem")