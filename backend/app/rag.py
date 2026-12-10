import functools
from dataclasses import dataclass
from pathlib import Path
import re
import os
from typing import TYPE_CHECKING

import numpy as np
from sentence_transformers import SentenceTransformer

if TYPE_CHECKING:
    # Only for type hints: a real import here would be circular
    from .vector_store import PgVectorStore

POLICY_DIR= Path(__file__).resolve().parent.parent / "data" / "policies"

# Small, fast embedding model that runs locally (384 dimensions)
EMBEDDING_MODEL="all-MiniLM-L6-v2"

# Results scoring below this are treated as "not relevant"
MIN_SCORE = 0.35

# Long sections are split into windows of this many words, with overlap
MAX_WORDS = 200
OVERLAP = 40

_embedder: SentenceTransformer | None = None

@dataclass
class Chunk:
    id:str
    source: str
    section: str
    text: str

def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")

def split_long(text: str) -> list[str]:
    words = text.split()
    if len(words) <= MAX_WORDS:
        return [text]
    step = MAX_WORDS - OVERLAP
    return [" ".join(words[start:start + MAX_WORDS]) for start in range(0, len(words), step)]

def chunk_markdown(path: Path) -> list[Chunk]:
      """Split a markdown file into one chunk per '## ' section."""
      sections: list[tuple[str, str]]= []
      heading, lines = "Overview", []

      for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            # A new section starts: save the previous one
            if lines:
                sections.append((heading, "\n".join(lines)))
            heading, lines = line[3:].strip(), []
        elif not line.startswith("# "):
            # Skip the document title; keep everything else
            lines.append(line)
      if lines:
        sections.append((heading, "\n".join(lines)))

      chunks = []
      for heading, body in sections:
        body = body.strip()
        if not body:
            continue
        for index, piece in enumerate(split_long(body)):
            chunks.append(Chunk(
                id=f"{path.stem}#{slugify(heading)}-{index}",
                source=path.name,
                section=heading,
                text=piece,
            ))
      return chunks

def get_embedder()-> SentenceTransformer:

    global _embedder
    if _embedder is None:
        _embedder= SentenceTransformer(EMBEDDING_MODEL)
    return _embedder


@functools.lru_cache(maxsize=1024)
def embed_query(query: str):
    return get_embedder().encode(query, normalize_embeddings=True)

def embedding_text(chunk: Chunk) -> str:
    return f"{chunk.source} - {chunk.section}: {chunk.text}"


class PolicyStore:
    """In-memory vector store over the policy documents."""

    def __init__(self, folder: Path = POLICY_DIR):
        self.model = get_embedder()

        # Chunk every markdown file in the folder
        self.chunks: list[Chunk] = []
        for path in sorted(folder.glob("*.md")):
            self.chunks.extend(chunk_markdown(path))

        # Contextual enrichment: include source and section in what gets embedded
        texts = [embedding_text(c) for c in self.chunks]

        # One normalised vector per chunk (a matrix: rows = chunks)
        self.vectors = self.model.encode(texts, normalize_embeddings=True)

    def search(self, query: str, top_k: int = 3) -> list[tuple[Chunk, float]]:
        # Embed the question with the SAME model, also normalised
        query_vector = embed_query(query)

        # Normalised vectors: dot product = cosine similarity, for every chunk at once
        scores = self.vectors @ query_vector

        # Highest scores first, keep the top k
        best = np.argsort(scores)[::-1][:top_k]

        # Drop weak matches, so irrelevant text never reaches the model
        return [(self.chunks[i], float(scores[i])) for i in best if scores[i] >= MIN_SCORE]


# Build the store once, on first use (loading the model takes a few seconds)
_store: "PolicyStore | PgVectorStore | None" = None


def get_store() -> "PolicyStore | PgVectorStore":
    """Return the configured store. Both have the same search() interface."""
    global _store
    if _store is None:
        if os.environ.get("VECTOR_STORE", "memory") == "pgvector":
            # Imported here to avoid a circular import
            from .vector_store import PgVectorStore
            _store = PgVectorStore()
        else:
            _store = PolicyStore()
    return _store

 
    