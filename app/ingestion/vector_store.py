
from pathlib import Path
import uuid
import chromadb

from chromadb.utils.embedding_functions import (
    SentenceTransformerEmbeddingFunction
)


# ---------------- CONFIGURATION ----------------

BASE_DIR = Path(__file__).resolve().parents[2]

CHROMA_PATH = BASE_DIR / "data" / "chroma_db"

COLLECTION_NAME = "ksbl_policies"


# ---------------- INITIALIZE CHROMADB ----------------

embedding_function = SentenceTransformerEmbeddingFunction(
    model_name="all-MiniLM-L6-v2"
)

client = chromadb.PersistentClient(
    path=str(CHROMA_PATH)
)

collection = client.get_or_create_collection(
    name=COLLECTION_NAME,
    embedding_function=embedding_function
)


# ---------------- STORE DOCUMENT CHUNKS ----------------

def store_chunks(chunks, document_name, category):

    if not chunks:
        return 0

    documents = []
    metadatas = []
    ids = []

    for chunk in chunks:

        documents.append(chunk["text"])

        metadata = {
            "document_name": document_name,
            "category": category
        }

        if chunk.get("page") is not None:
            metadata["page"] = chunk["page"]

        if chunk.get("section"):
            metadata["section"] = chunk["section"]

        metadatas.append(metadata)

        ids.append(str(uuid.uuid4()))

    collection.add(
        documents=documents,
        metadatas=metadatas,
        ids=ids
    )

    return len(documents)


# ---------------- DELETE DOCUMENT CHUNKS ----------------

def delete_document_chunks(document_name, category):
    """Remove every stored chunk of one document in one category."""

    collection.delete(
        where={
            "$and": [
                {"document_name": document_name},
                {"category": category}
            ]
        }
    )


# ---------------- GET COLLECTION ----------------

def get_collection():
    return collection
