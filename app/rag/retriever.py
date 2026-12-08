
from app.ingestion.vector_store import get_collection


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

    for document, metadata, distance in zip(
        documents,
        metadatas,
        distances
    ):

        retrieved_chunks.append({
            "text": document,
            "document_name": metadata.get("document_name"),
            "category": metadata.get("category"),
            "page": metadata.get("page"),
            "distance": distance
        })

    return retrieved_chunks
