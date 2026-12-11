# json turns Python dictionaries into text, one record per line
import json
import os
import sys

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
    """Write one audit record as a JSON line: to a file locally, or to stdout in containers."""
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        **fields,
    }
    line = json.dumps(record, default=str)

    # Read the setting on every call, so .env and container settings both work
    if os.environ.get("AUDIT_SINK", "file") == "stdout":
        # Containers: print it; the platform (Docker, CloudWatch) collects stdout
        print(line, file=sys.stdout, flush=True)
    else:
        # Local development: append to logs/audit.jsonl as before
        with AUDIT_FILE.open("a", encoding="utf-8") as file:
            file.write(line + "\n")