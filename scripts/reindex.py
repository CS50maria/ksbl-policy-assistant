"""
Re-process every uploaded policy document.

Run this after changing how documents are extracted or chunked, so the
vector database matches the new code. Stop the backend first and start it
again afterwards (it keeps its own copy of the database in memory).

Run from the project root:
    python -m scripts.reindex
"""

from app.ingestion.ingest import ingest_document
from app.ingestion.vector_store import delete_document_chunks
from app.main import ALLOWED_EXTENSIONS, POLICY_CATEGORIES, POLICY_DIR


def main():

    total_documents = 0
    total_chunks = 0

    for category in POLICY_CATEGORIES:

        folder = POLICY_DIR / category

        if not folder.is_dir():
            continue

        for file_path in sorted(folder.iterdir()):

            if file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
                continue

            delete_document_chunks(file_path.name, category)

            try:
                result = ingest_document(file_path=file_path, category=category)
            except Exception as error:
                print(f"FAILED  {category}/{file_path.name}: {error}")
                continue

            total_documents += 1
            total_chunks += result["total_chunks"]
            print(f"OK      {category}/{file_path.name}: "
                  f"{result['total_chunks']} chunks")

    print(f"\nRe-indexed {total_documents} documents into {total_chunks} chunks.")


if __name__ == "__main__":
    main()
