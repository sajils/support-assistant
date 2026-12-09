import asyncio
import json
import os

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

# Importing agent also imports llm.py, which loads the .env file
from .agent import stream_agent
from .audit import audit, new_conversation_id
from .context import RequestContext


# ===== The app =====
# title and version appear in the automatic documentation at /docs
app = FastAPI(title="FreshCart Support API", version="1.0.0")

# CORS: allow ONLY our React frontend's address to call this API from a browser
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.environ.get("FRONTEND_URL", "http://localhost:5173")],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ===== Authentication =====
# Demo tokens standing in for real login. In production this would verify a signed
# JWT (checking signature, expiry and issuer) and read the customer id from its claims.
DEMO_TOKENS = {
    "demo-token-cust-001": "CUST-001",
    "demo-token-cust-002": "CUST-002",
}

# HTTPBearer reads the "Authorization: Bearer <token>" header for us,
# and adds an "Authorize" button to the /docs page
bearer = HTTPBearer()


def get_customer_id(credentials: HTTPAuthorizationCredentials = Depends(bearer)) -> str:
    """A dependency: FastAPI runs this BEFORE any route that asks for it."""
    customer_id = DEMO_TOKENS.get(credentials.credentials)
    if customer_id is None:
        # 401 = "we don't know who you are"
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return customer_id


# ===== Conversation storage (in memory for now) =====
# { conversation_id: {"customer_id": "...", "messages": [...]} }
CONVERSATIONS: dict[str, dict] = {}

# One lock per conversation, so two requests can't change the same history at once
LOCKS: dict[str, asyncio.Lock] = {}


def get_conversation(conversation_id: str | None, customer_id: str) -> tuple[str, dict]:
    """Return an existing conversation, or start a new one if no id was given."""
    if conversation_id is None:
        conversation_id = new_conversation_id()
        CONVERSATIONS[conversation_id] = {"customer_id": customer_id, "messages": []}
        LOCKS[conversation_id] = asyncio.Lock()

    conversation = CONVERSATIONS.get(conversation_id)

    # Unknown id, or another customer's conversation: both look like "not found",
    # so we never reveal that someone else's conversation exists
    if conversation is None or conversation["customer_id"] != customer_id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation_id, conversation


# ===== Request and response shapes (validated automatically) =====
class ChatRequest(BaseModel):
    # Leave empty to start a new conversation
    conversation_id: str | None = None
    # 1 to 2000 characters; anything else gets an automatic 422 error
    message: str = Field(min_length=1, max_length=2000)


class ChatResponse(BaseModel):
    conversation_id: str
    answer: str


def sse(event: dict) -> str:
    # Format one Server-Sent Event: "data: <json>" followed by a blank line
    return f"data: {json.dumps(event)}\n\n"


# ===== Routes =====
@app.get("/health")
async def health():
    # Used by load balancers and monitoring to check the service is alive
    return {"status": "ok"}


@app.post("/v1/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, customer_id: str = Depends(get_customer_id)):
    """Non-streaming: returns the whole answer at once. Handy for tests and simple clients."""
    conversation_id, conversation = get_conversation(request.conversation_id, customer_id)
    context = RequestContext(customer_id=customer_id, conversation_id=conversation_id)

    # Only one request at a time per conversation
    async with LOCKS[conversation_id]:
        audit("user_message", conversation_id=conversation_id, customer_id=customer_id, message=request.message)
        conversation["messages"].append({"role": "user", "content": request.message})

        # Collect all the text events into one answer
        parts = []
        async for event in stream_agent(conversation["messages"], context):
            if event["type"] == "text":
                parts.append(event["text"])

    return ChatResponse(conversation_id=conversation_id, answer="".join(parts))


@app.post("/v1/chat/stream")
async def chat_stream(request: ChatRequest, customer_id: str = Depends(get_customer_id)):
    """Streaming: sends events as Server-Sent Events while the agent works."""
    # Auth and ownership are checked HERE, before streaming starts,
    # so a bad request still gets a proper 401 or 404 status code
    conversation_id, conversation = get_conversation(request.conversation_id, customer_id)
    context = RequestContext(customer_id=customer_id, conversation_id=conversation_id)

    async def event_stream():
        async with LOCKS[conversation_id]:
            # First event: tell the client which conversation this is
            yield sse({"type": "start", "conversation_id": conversation_id})

            # Remember the history length, so we can undo this turn if it fails
            history_length = len(conversation["messages"])

            audit("user_message", conversation_id=conversation_id, customer_id=customer_id,
                  message=request.message)
            conversation["messages"].append({"role": "user", "content": request.message})

            try:
                # Forward every agent event to the browser as it happens
                async for event in stream_agent(conversation["messages"], context):
                    yield sse(event)
            except Exception as error:
                # Roll back this turn, so a half-finished exchange doesn't corrupt the history
                del conversation["messages"][history_length:]
                audit("stream_error", conversation_id=conversation_id, error=repr(error))
                # Never send internal error details to the customer
                yield sse({"type": "error", "message": "Sorry, something went wrong. Please try again."})

    # text/event-stream tells the browser this is SSE; no-cache stops proxies buffering it
    return StreamingResponse(event_stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})