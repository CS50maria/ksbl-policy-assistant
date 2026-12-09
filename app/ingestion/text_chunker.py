"""
Split extracted document text into chunks for the vector database.

Policy documents are written as numbered sections and rules, so the chunker
follows that structure instead of cutting every N characters:

- A chunk never ends in the middle of a sentence.
- Consecutive chunks overlap by one whole sentence.
- Every chunk starts with its section heading (e.g. "1. Attendance Policy"),
  so a rule stays connected to its topic even in the middle of a section.
- A new section always starts a new chunk.
"""

import re


# A heading line: "1. Attendance Policy", "## Leave" (Word headings) or a
# short title line without a full stop. Rules like "1.2 A student..." are not.
NUMBERED_HEADING = re.compile(r"^\d{1,2}\.\s+[A-Z][^.]{0,80}$")
MARKED_HEADING = re.compile(r"^#{1,3}\s+(.{1,100})$")

# Split after . ! ? when the next sentence starts with a capital letter,
# a quote, a bracket, or a sub-rule number such as "1.2 ".
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'(]|\d+\.\d+\s)")


def _heading_of(line):
    """Return the heading text if this line is a heading, else None."""

    marked = MARKED_HEADING.match(line)
    if marked:
        return marked.group(1).strip()

    if NUMBERED_HEADING.match(line):
        return line

    return None


def _split_long_sentence(sentence, limit):
    """Last resort for a sentence longer than a whole chunk: cut at spaces."""

    words, part, parts = sentence.split(), [], []

    for word in words:
        if part and len(" ".join(part + [word])) > limit:
            parts.append(" ".join(part))
            part = []
        part.append(word)

    if part:
        parts.append(" ".join(part))

    return parts


def _sections(text, heading):
    """Yield (heading, paragraph_text) pieces in document order."""

    paragraph = []

    for raw_line in text.splitlines():

        line = " ".join(raw_line.split())

        if not line:
            continue

        new_heading = _heading_of(line)

        if new_heading:
            if paragraph:
                yield heading, " ".join(paragraph)
                paragraph = []
            heading = new_heading
            continue

        # Lines in a PDF are often wrapped mid-sentence; join them back
        paragraph.append(line)

    if paragraph:
        yield heading, " ".join(paragraph)


def split_text_into_chunks(
    pages,
    chunk_size=600,
    overlap_sentences=1
):
    """
    pages: [{"page": int or None, "text": str}, ...]
    Returns [{"text": str, "page": int or None, "section": str or None}, ...]
    """

    chunks = []
    heading = None  # a section can continue onto the next page

    for page_data in pages:

        page_number = page_data["page"]
        sections = list(_sections(page_data["text"] or "", heading))

        # Group consecutive pieces of the same section together
        grouped = []
        for section_heading, paragraph in sections:
            if grouped and grouped[-1][0] == section_heading:
                grouped[-1][1].append(paragraph)
            else:
                grouped.append((section_heading, [paragraph]))

        for section_heading, paragraphs in grouped:

            heading = section_heading
            prefix = f"{section_heading}\n" if section_heading else ""
            budget = max(chunk_size - len(prefix), 200)

            sentences = []
            for paragraph in paragraphs:
                for sentence in SENTENCE_BREAK.split(paragraph):
                    sentence = sentence.strip()
                    if not sentence:
                        continue
                    if len(sentence) > budget:
                        sentences.extend(_split_long_sentence(sentence, budget))
                    else:
                        sentences.append(sentence)

            current = []

            for sentence in sentences:

                if current and len(" ".join(current + [sentence])) > budget:

                    chunks.append({
                        "text": prefix + " ".join(current),
                        "page": page_number,
                        "section": section_heading
                    })

                    # Overlap: carry the last sentence(s) into the next chunk
                    carry = current[-overlap_sentences:] if overlap_sentences else []
                    if len(" ".join(carry + [sentence])) > budget:
                        carry = []
                    current = carry

                current.append(sentence)

            if current:
                chunks.append({
                    "text": prefix + " ".join(current),
                    "page": page_number,
                    "section": section_heading
                })

    return chunks
