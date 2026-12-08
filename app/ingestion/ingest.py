
from pathlib import Path

from app.ingestion.document_processor import (
    extract_document_text
)

from app.ingestion.text_chunker import (
    split_text_into_chunks
)

from app.ingestion.vector_store import (
    store_chunks
)


def ingest_document(file_path, category):

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(
            f"Document not found: {file_path}"
        )

    # Step 1: Extract document text
    pages = extract_document_text(file_path)

    if not pages or not any(
        page["text"].strip() for page in pages
    ):
        raise ValueError(
            "No readable text found in the document."
        )

    # Step 2: Divide text into chunks
    chunks = split_text_into_chunks(pages)

    if not chunks:
        raise ValueError(
            "No text chunks could be created."
        )

    # Step 3: Generate embeddings and store chunks
    stored_count = store_chunks(
        chunks=chunks,
        document_name=file_path.name,
        category=category
    )

    return {
        "success": True,
        "document_name": file_path.name,
        "category": category,
        "total_chunks": stored_count,
        "message": "Document processed and stored successfully."
    }
