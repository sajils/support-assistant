# json turns Python dictionaries into text, one record per line
import json

# uuid creates random unique IDs
import uuid

# datetime and timezone give us an accurate UTC timestamp
from datetime import datetime, timezone

# Path builds file paths that work on Windows and Mac/Linux
from pathlib import Path


# The logs folder sits inside backend/ (one level up from this app/ folder)
LOG_DIR = Path(__file__).resolve().parent.parent / "logs"

# Create the folder if it doesn't exist yet (no error if it already does)
LOG_DIR.mkdir(exist_ok=True)

# The file every audit record is appended to
AUDIT_FILE = LOG_DIR / "audit.jsonl"


def new_conversation_id() -> str:
    # A short random ID, e.g. "a1b2c3d4e5f6", to group records from one conversation
    return uuid.uuid4().hex[:12]


def audit(event: str, **fields) -> None:
    """Append one audit record as a single line of JSON."""

    # Build the record: timestamp + event name + whatever extra fields were passed in.
    # **fields collects any named arguments into a dictionary,
    # e.g. audit("tool_call", tool="search_policies") → fields = {"tool": "search_policies"}
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        **fields,   # spread the extra fields into the record (like {...fields} in JavaScript)
    }

    # Open the file in "a" (append) mode, so earlier records are kept
    with AUDIT_FILE.open("a", encoding="utf-8") as file:
        # default=str converts anything JSON can't handle (like Decimal or dates) into text
        file.write(json.dumps(record, default=str) + "\n")