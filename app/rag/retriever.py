
from app.ingestion.vector_store import get_collection


# ---------------- RELEVANCE FILTER ----------------
# ChromaDB returns a distance for each chunk (squared L2 on normalized
# embeddings: 0 = identical, 2 = unrelated, lower is closer).
# Measured on the sample policies: questions the policies answer had a
# closest chunk at 0.37-0.64; unrelated questions ("cafeteria menu",
# "cricket", "hi") were at 0.89 or more.

# Chunks further than this are never used.
RELEVANCE_MAX_DISTANCE = 0.80

# Chunks much further than the best match are also dropped, so an
# answer only cites the documents it actually came from.
RELEVANCE_MARGIN = 0.15


def retrieve_relevant_chunks(
    question,
    allowed_categories,
    top_k=5
):

    if not question.strip():
        raise ValueError("Please provide a question.")

    if not allowed_categories:
        raise ValueError("No permitted policy categories provided.")

    collection = get_collection()

    # Search only within categories the user is permitted to access
    results = collection.query(
        query_texts=[question],
        n_results=top_k,
        where={
            "category": {
                "$in": allowed_categories
            }
        },
        include=["documents", "metadatas", "distances"]
    )

    retrieved_chunks = []

    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    best_distance = min(distances) if distances else None

    for document, metadata, distance in zip(
        documents,
        metadatas,
        distances
    ):

        # Skip chunks that are not relevant enough to the question
        if distance > RELEVANCE_MAX_DISTANCE:
            continue

        if distance > best_distance + RELEVANCE_MARGIN:
            continue

        retrieved_chunks.append({
            "text": document,
            "document_name": metadata.get("document_name"),
            "category": metadata.get("category"),
            "page": metadata.get("page"),
            "distance": distance
        })

    return retrieved_chunks
