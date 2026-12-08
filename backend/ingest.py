import hashlib

from app.db import connect, init_schema
from app.rag import POLICY_DIR, chunk_markdown, embedding_text, get_embedder


def content_hash(text: str) -> str:
    # A fingerprint of the chunk: changes only when the content changes
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main():
    conn = connect()
    init_schema(conn)

    # What's already stored: {chunk id: hash}
    existing = dict(conn.execute("SELECT id, content_hash FROM policy_chunks").fetchall())

    # Chunk every document; collect only new or changed chunks
    current_ids, changed = set(), []
    for path in sorted(POLICY_DIR.glob("*.md")):
        for chunk in chunk_markdown(path):
            current_ids.add(chunk.id)
            text = embedding_text(chunk)
            digest = content_hash(text)
            if existing.get(chunk.id) != digest:
                changed.append((chunk, text, digest))

    # Embed only what changed, in one batch
    if changed:
        vectors = get_embedder().encode([text for _, text, _ in changed], normalize_embeddings=True)
        # One transaction: all upserts succeed or none do
        with conn.transaction():
            for (chunk, _, digest), vector in zip(changed, vectors):
                conn.execute(
                    """
                    INSERT INTO policy_chunks (id, source, section, content, content_hash, embedding)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO UPDATE SET
                        source = EXCLUDED.source,
                        section = EXCLUDED.section,
                        content = EXCLUDED.content,
                        content_hash = EXCLUDED.content_hash,
                        embedding = EXCLUDED.embedding,
                        updated_at = now()
                    """,
                    (chunk.id, chunk.source, chunk.section, chunk.text, digest, vector),
                )

    # Remove chunks whose section or document no longer exists
    stale = set(existing) - current_ids
    if stale:
        conn.execute("DELETE FROM policy_chunks WHERE id = ANY(%s)", (list(stale),))

    row = conn.execute("SELECT count(*) FROM policy_chunks").fetchone()
    total = row[0] if row else 0
    print(f"Embedded {len(changed)} new/changed, removed {len(stale)} stale, {total} chunks stored.")


if __name__ == "__main__":
    main()