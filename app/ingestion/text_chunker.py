
def split_text_into_chunks(
    pages,
    chunk_size=500,
    chunk_overlap=100
):
    chunks = []

    for page_data in pages:

        text = page_data["text"]
        page_number = page_data["page"]

        # Clean unnecessary whitespace
        text = " ".join(text.split())

        if not text:
            continue

        start = 0

        while start < len(text):

            end = start + chunk_size

            chunk_text = text[start:end].strip()

            if chunk_text:

                chunks.append({
                    "text": chunk_text,
                    "page": page_number
                })

            if end >= len(text):
                break

            start = end - chunk_overlap

    return chunks
