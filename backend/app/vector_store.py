from .db import connect
from .rag import Chunk, MIN_SCORE, get_embedder

# Standard RRF constant; dampens the advantage of rank 1 over rank 2
RRF_K = 60

# How many candidates each search contributes before fusion
CANDIDATES = 20


class PgVectorStore:
    """Hybrid (vector + keyword) search over policy chunks in PostgreSQL."""

    def __init__(self):
        self.conn = connect()
        self.model = get_embedder()

    def _vector_search(self, query_vector, limit: int):
        # <=> is cosine distance; 1 - distance = cosine similarity
        return self.conn.execute(
            """
            SELECT id, source, section, content, 1 - (embedding <=> %s) AS similarity
            FROM policy_chunks
            ORDER BY embedding <=> %s
            LIMIT %s
            """,
            (query_vector, query_vector, limit),
        ).fetchall()

    def _keyword_search(self, query: str, limit: int):
        # websearch_to_tsquery accepts normal text, e.g. "48 hours refund"
        return self.conn.execute(
            """
            SELECT id, source, section, content,
                   ts_rank(search_tsv, websearch_to_tsquery('english', %s)) AS rank
            FROM policy_chunks
            WHERE search_tsv @@ websearch_to_tsquery('english', %s)
            ORDER BY rank DESC
            LIMIT %s
            """,
            (query, query, limit),
        ).fetchall()

    def search(self, query: str, top_k: int = 3) -> list[tuple[Chunk, float]]:
        query_vector = self.model.encode(query, normalize_embeddings=True)

        vector_rows = self._vector_search(query_vector, CANDIDATES)
        keyword_rows = self._keyword_search(query, CANDIDATES)

        # Reciprocal Rank Fusion: add 1 / (k + rank) from each list a chunk appears in
        fused: dict[str, dict] = {}
        for rank, (cid, source, section, content, similarity) in enumerate(vector_rows, start=1):
            entry = fused.setdefault(cid, {"chunk": Chunk(cid, source, section, content),
                                           "similarity": 0.0, "keyword": False, "rrf": 0.0})
            entry["similarity"] = float(similarity)
            entry["rrf"] += 1 / (RRF_K + rank)

        for rank, (cid, source, section, content, _) in enumerate(keyword_rows, start=1):
            entry = fused.setdefault(cid, {"chunk": Chunk(cid, source, section, content),
                                           "similarity": 0.0, "keyword": False, "rrf": 0.0})
            entry["keyword"] = True
            entry["rrf"] += 1 / (RRF_K + rank)

        # Relevance gate: keep a chunk if it's semantically close OR matched keywords
        relevant = [e for e in fused.values() if e["similarity"] >= MIN_SCORE or e["keyword"]]

        # Highest fused score first
        relevant.sort(key=lambda e: e["rrf"], reverse=True)

        # Return the same shape as the in-memory store: (Chunk, similarity)
        return [(e["chunk"], e["similarity"]) for e in relevant[:top_k]]