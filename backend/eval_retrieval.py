from app.rag import get_store

# Labelled test set: a question, and the (source, section) that should be retrieved.
# Some questions deliberately avoid the policy's own words, to test semantic search.
TEST_CASES = [
    ("How long do refunds take for missing items?", ("refunds.md", "Missing items")),
    ("When do I get my money back?", ("refunds.md", "Missing items")),
    ("My eggs arrived smashed, what can I do?", ("refunds.md", "Damaged items")),
    ("Can you refund me in cash?", ("refunds.md", "Refund method")),
    ("The driver is really late, do I get anything?", ("delivery.md", "Late deliveries")),
    ("What times can you deliver?", ("delivery.md", "Delivery slots")),
    ("I wasn't home when the driver came", ("delivery.md", "Missed deliveries")),
    ("I don't want replacement products", ("substitutions.md", "Turning off substitutions")),
    ("Can I refuse a swapped item at the door?", ("substitutions.md", "Rejecting a substitution")),
    ("I had an allergic reaction to something you delivered", ("allergens.md", "Allergen safety concerns")),
]
def main(top_k: int = 3):
    store = get_store()
    hits, reciprocal_ranks = 0, []

    for question, expected in TEST_CASES:
        results = store.search(question, top_k=top_k)
        found = [(chunk.source, chunk.section) for chunk, _ in results]

        # Rank of the expected chunk (1-based), or None if it wasn't retrieved
        rank = found.index(expected) + 1 if expected in found else None
        hits += rank is not None
        reciprocal_ranks.append(1 / rank if rank else 0.0)

        status = f"rank {rank}" if rank else "MISS"
        print(f"[{status:>6}] {question}")
        if not rank:
            print(f"          expected {expected}, got {found}")

    print(f"\nHit rate@{top_k}: {hits / len(TEST_CASES):.0%}")
    print(f"MRR: {sum(reciprocal_ranks) / len(reciprocal_ranks):.2f}")


if __name__ == "__main__":
  main()