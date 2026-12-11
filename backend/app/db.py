import os
from typing import LiteralString, cast

import psycopg
from dotenv import load_dotenv
from pgvector.psycopg import register_vector

load_dotenv()

DATABASE_URL= os.environ.get(
    "DATABASE_URL", "postgresql://freshcart:freshcart@localhost:5432/freshcart"
)

# Must match the embedding model's output size (all-MiniLM-L6-v2 = 384)
EMBEDDING_DIM = 384

SCHEMA= f"""
CREATE TABLE IF NOT EXISTS policy_chunks(
  id  TEXT PRIMARY KEY,
  source TEXT  NOT NULL,
  section TEXT NOT NULL,
  content TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  embedding vector({EMBEDDING_DIM}) NOT NULL,
  search_tsv tsvector GENERATED ALWAYS AS
            (to_tsvector('english', section || ' ' || content)) STORED,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- HNSW index for fast approximate cosine search
CREATE INDEX IF NOT EXISTS policy_chunks_embedding_idx
    ON policy_chunks USING hnsw (embedding vector_cosine_ops);

-- GIN index for fast keyword search
CREATE INDEX IF NOT EXISTS policy_chunks_tsv_idx
    ON policy_chunks USING gin (search_tsv);
"""

REFUND_SCHEMA = """CREATE TABLE IF NOT EXISTS refund_requests (
                    id SERIAL PRIMARY KEY, 
                    idempotency_key TEXT NOT NULL UNIQUE,
                    customer_id TEXT NOT NULL,
                    order_number TEXT NOT NULL,
                    amount_pence INTEGER NOT NULL CHECK(amount_pence > 0),
                    reason TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('approved', 'pending', 'rejected')),
                    decided_by TEXT, 
                    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
                    decided_at       TIMESTAMPTZ
                   ); """


def connect()-> psycopg.Connection:
    conn = psycopg.connect(DATABASE_URL, autocommit=True)
    # Enable pgvector in this database (safe to run every time)
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    # Teach psycopg to send and receive NumPy arrays as vectors
    register_vector(conn)
    return conn

def init_schema(conn: psycopg.Connection) -> None:
    # SCHEMA is an f-string built only from the EMBEDDING_DIM constant (no user input),
    # so it's safe to tell the type checker to treat it as fixed SQL text
    conn.execute(cast(LiteralString, SCHEMA))

def init_refund_schema(conn: psycopg.Connection) -> None:
    conn.execute(REFUND_SCHEMA)

def check_database() -> None:
    """Raise an error if the database can't be reached within 3 seconds."""
    # "with" closes this short-lived connection automatically
    with psycopg.connect(DATABASE_URL, connect_timeout=3) as conn:
        conn.execute("SELECT 1")