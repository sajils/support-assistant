import asyncio
import json
# math.ceil rounds the Retry-After seconds up to a whole number
import math
import os

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from .agent import stream_agent
from .audit import audit, new_conversation_id
from .context import RequestContext
from .resilience import RateLimiter
from .db import check_database

# ===== Settings =====
REQUEST_DEADLINE_SECONDS = float(os.environ.get("REQUEST_DEADLINE_SECONDS", "90"))
RATE_LIMIT_PER_MINUTE = int(os.environ.get("RATE_LIMIT_PER_MINUTE", "10"))

# ===== App and CORS =====
app = FastAPI(title="FreshCart Support API", version="1.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.environ.get("FRONTEND_URL", "http://localhost:5173")],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Retry-After"],
)

# ===== Authentication =====
DEMO_TOKENS = {"demo-token-cust-001": "CUST-001", "demo-token-cust-002": "CUST-002"}
bearer = HTTPBearer()


def get_customer_id(credentials: HTTPAuthorizationCredentials = Depends(bearer)) -> str:
    customer_id = DEMO_TOKENS.get(credentials.credentials)
    if customer_id is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return customer_id


# ===== Rate limiting =====
# One limiter for the whole process (in production: Redis, shared by all servers)
limiter = RateLimiter(max_requests=RATE_LIMIT_PER_MINUTE, window_seconds=60)


# A dependency that USES another dependency: FastAPI runs get_customer_id first,
# then passes its result in here. Routes only need to ask for this one.
def enforce_rate_limit(customer_id: str = Depends(get_customer_id)) -> str:
    retry_after = limiter.check(customer_id)
    if retry_after is not None:
        audit("rate_limited", customer_id=customer_id, retry_after_seconds=round(retry_after, 1))
        # 429 = Too Many Requests; Retry-After tells the client how long to wait
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please wait and try again.",
            headers={"Retry-After": str(math.ceil(retry_after))},
        )
    return customer_id


# ===== Conversations (in memory) =====
CONVERSATIONS: dict[str, dict] = {}
LOCKS: dict[str, asyncio.Lock] = {}


def get_conversation(conversation_id: str | None, customer_id: str) -> tuple[str, dict]:
    if conversation_id is None:
        conversation_id = new_conversation_id()
        CONVERSATIONS[conversation_id] = {"customer_id": customer_id, "messages": []}
        LOCKS[conversation_id] = asyncio.Lock()
    conversation = CONVERSATIONS.get(conversation_id)
    if conversation is None or conversation["customer_id"] != customer_id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation_id, conversation


# ===== Request and response shapes =====
class ChatRequest(BaseModel):
    conversation_id: str | None = None
    message: str = Field(min_length=1, max_length=2000)


class ChatResponse(BaseModel):
    conversation_id: str
    answer: str


def sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


# ===== Routes =====
@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/ready")
async def ready():
    """Readiness: can this instance actually serve requests right now?"""
    try:
        # The database check is blocking, so run it in a worker thread
        await asyncio.to_thread(check_database)
    except Exception as error:
        audit("not_ready", error=repr(error))
        # 503 tells the load balancer: don't send traffic here yet
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {"status": "ready"}


@app.post("/v1/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, customer_id: str = Depends(enforce_rate_limit)):
    conversation_id, conversation = get_conversation(request.conversation_id, customer_id)
    context = RequestContext(customer_id=customer_id, conversation_id=conversation_id)

    async with LOCKS[conversation_id]:
        history_length = len(conversation["messages"])
        audit("user_message", conversation_id=conversation_id, customer_id=customer_id, message=request.message)
        conversation["messages"].append({"role": "user", "content": request.message})

        parts = []
        try:
            # Deadline: the whole turn must finish within this many seconds
            async with asyncio.timeout(REQUEST_DEADLINE_SECONDS):
                async for event in stream_agent(conversation["messages"], context):
                    if event["type"] == "text":
                        parts.append(event["text"])
        except Exception as error:
            # Undo this turn so the history stays valid, then return a safe error
            del conversation["messages"][history_length:]
            audit("chat_error", conversation_id=conversation_id, error=repr(error))
            raise HTTPException(status_code=503, detail="The assistant is temporarily unavailable. Please try again.")

    return ChatResponse(conversation_id=conversation_id, answer="".join(parts))


@app.post("/v1/chat/stream")
async def chat_stream(request: ChatRequest, customer_id: str = Depends(enforce_rate_limit)):
    conversation_id, conversation = get_conversation(request.conversation_id, customer_id)
    context = RequestContext(customer_id=customer_id, conversation_id=conversation_id)

    async def event_stream():
        async with LOCKS[conversation_id]:
            yield sse({"type": "start", "conversation_id": conversation_id})
            history_length = len(conversation["messages"])
            audit("user_message", conversation_id=conversation_id, customer_id=customer_id,
                  message=request.message)
            conversation["messages"].append({"role": "user", "content": request.message})

            try:
                # Deadline for the whole turn; exceeding it raises TimeoutError
                async with asyncio.timeout(REQUEST_DEADLINE_SECONDS):
                    async for event in stream_agent(conversation["messages"], context):
                        yield sse(event)
            except Exception as error:
                del conversation["messages"][history_length:]
                audit("stream_error", conversation_id=conversation_id, error=repr(error))
                yield sse({"type": "error", "message": "Sorry, something went wrong. Please try again."})

            except asyncio.CancelledError:
                # The client disconnected (e.g. pressed Stop): undo this half-finished turn
                del conversation["messages"][history_length:]
                audit("stream_cancelled", conversation_id=conversation_id)
                # Re-raise so the server finishes cancelling cleanly
                raise

    return StreamingResponse(event_stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})

class Feedback(BaseModel):
    conversation_id: str
    helpful: bool
    comment: str | None = Field(default=None, max_length=500)


@app.post("/v1/feedback")
async def feedback(item: Feedback, customer_id: str = Depends(get_customer_id)):
    # Only accept feedback on the customer's own conversations (404 otherwise)
    get_conversation(item.conversation_id, customer_id)
    audit("user_feedback", conversation_id=item.conversation_id, customer_id=customer_id,
          helpful=item.helpful, comment=item.comment)
    return {"status": "recorded"}