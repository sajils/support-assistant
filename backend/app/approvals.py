import os
from datetime import datetime, timezone
from decimal import Decimal

from .audit import audit
from .context import RequestContext
from .db import connect, init_refund_schema


# Read the auto-approval limit from the environment (default £10.00).
# The model never sees or controls this number.
AUTO_APPROVE_LIMIT = Decimal(os.environ.get("AUTO_APPROVE_LIMIT_GBP", "10.00"))

# Keep one database connection for this module, opened on first use
_conn = None


def get_conn():
    global _conn
    if _conn is None:
        _conn = connect()
        # Make sure the refund table exists
        init_refund_schema(_conn)
    return _conn


def to_pence(amount: Decimal) -> int:
    # £12.50 → 1250 pence
    return int(amount * 100)


def make_idempotency_key(customer_id: str, order_number: str, amount: Decimal) -> str:
    # The same customer, order and amount always produce the same key,
    # so asking twice can never create two refunds
    return f"{customer_id}:{order_number}:{amount:.2f}"


def create_refund_request(context: RequestContext, order_number: str, amount: Decimal, reason: str) -> dict:
    """Apply the refund policy and record the request. Returns what happened."""

    # ----- The policy, decided in CODE -----
    # At or below the limit: approve automatically. Above it: a human must decide.
    if amount <= AUTO_APPROVE_LIMIT:
        status, decided_by, decided_at = "approved", "auto-policy", datetime.now(timezone.utc)
    else:
        status, decided_by, decided_at = "pending", None, None

    key = make_idempotency_key(context.customer_id, order_number, amount)

    # ----- Insert, unless this exact request already exists -----
    # ON CONFLICT DO NOTHING: if the idempotency key is already there, insert nothing.
    # RETURNING gives back the new row's id and status (or nothing if it was a duplicate).
    row = get_conn().execute(
        """
        INSERT INTO refund_requests
            (idempotency_key, customer_id, order_number, amount_pence, reason, status, decided_by, decided_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (idempotency_key) DO NOTHING
        RETURNING id, status
        """,
        (key, context.customer_id, order_number, to_pence(amount), reason, status, decided_by, decided_at),
    ).fetchone()

    # ----- Duplicate: return the existing request instead of creating a new one -----
    if row is None:
        existing = get_conn().execute(
            "SELECT id, status FROM refund_requests WHERE idempotency_key = %s", (key,)
        ).fetchone()
        if existing is None:
            # Only possible if the row was deleted between the insert and this read
            raise RuntimeError(f"Refund request with key {key} vanished after conflict")
        existing_id, existing_status = existing
        audit("refund_duplicate", conversation_id=context.conversation_id,
              customer_id=context.customer_id, request_id=existing_id)
        return {"id": existing_id, "status": existing_status, "duplicate": True}

    # ----- New request recorded -----
    request_id, saved_status = row
    audit("refund_requested", conversation_id=context.conversation_id, customer_id=context.customer_id,
          request_id=request_id, order_number=order_number, amount_gbp=str(amount), status=saved_status)
    return {"id": request_id, "status": saved_status, "duplicate": False}


def list_pending() -> list[tuple]:
    # All requests waiting for a human, oldest first
    return get_conn().execute(
        """
        SELECT id, customer_id, order_number, amount_pence, reason, created_at
        FROM refund_requests
        WHERE status = 'pending'
        ORDER BY created_at
        """
    ).fetchall()


def decide(request_id: int, approve: bool, reviewer: str) -> bool:
    """Record a human decision. Returns False if the request wasn't pending."""
    new_status = "approved" if approve else "rejected"

    # "AND status = 'pending'" means a request can only be decided once:
    # approving an already-decided request changes nothing
    row = get_conn().execute(
        """
        UPDATE refund_requests
        SET status = %s, decided_by = %s, decided_at = now()
        WHERE id = %s AND status = 'pending'
        RETURNING id
        """,
        (new_status, reviewer, request_id),
    ).fetchone()

    if row:
        audit("refund_decided", request_id=request_id, status=new_status, reviewer=reviewer)
    return row is not None